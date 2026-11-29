from argparse import (
	ArgumentParser,
	ArgumentTypeError,
)
from asyncio import (
	Event,
	run,
)
from io import BytesIO
from logging import (
	CRITICAL,
	disable,
	root,
)
from platform import (
	platform,
	python_version,
)
from statistics import median
from time import perf_counter_ns
from types import TracebackType
from typing import (
	Any,
	Awaitable,
	Callable,
	Iterable,
	Optional,
	Protocol,
)
from wsgiref.util import setup_testing_defaults

from RedStar import (
	Application,
	Request,
	RequestRunner,
	Response,
)
from RedStar.Adapter.WSGI import WSGIApplication

__all__ = ()


class WSGIApp(Protocol):
	def __call__(
		self,
		environ: dict[str, Any],
		start_response: Callable[..., Callable[[bytes], None]],
	) -> Iterable[bytes]:
		...


class ASGIApp(Protocol):
	def __call__(
		self,
		scope: dict[str, Any],
		receive: Callable[[], Awaitable[dict[str, Any]]],
		send: Callable[[dict[str, Any]], Awaitable[None]],
	) -> Awaitable[None]:
		...


class Handler(RequestRunner):
	def run(
		self,
		request: Request,
	) -> Response:
		return Response(
			body=b'ok',
			format='text/plain',
		)


class FalconHandler:
	def on_get(
		self,
		request: Any,
		response: Any,
		value: Optional[str] = None,
	) -> None:
		response.data = b'ok'
		response.content_type = 'text/plain'
		return


class ASGIClient:
	def __init__(
		self,
		path: str,
	):
		self.scope: dict[str, Any] = {
			'type': 'http',
			'asgi': {'version': '3.0', 'spec_version': '2.4'},
			'http_version': '1.1',
			'method': 'GET',
			'scheme': 'http',
			'path': path,
			'raw_path': path.encode('ascii'),
			'query_string': b'',
			'root_path': '',
			'headers': [(b'host', b'127.0.0.1')],
			'client': ('127.0.0.1', 12345),
			'server': ('127.0.0.1', 80),
		}
		self.received = False
		self.status = 0
		self.body = bytearray()
		self.completed = False
		self.disconnected: Event = Event()
		return

	async def receive(self) -> dict[str, Any]:
		if not self.received:
			self.received = True
			return {'type': 'http.request', 'body': b'', 'more_body': False}
		await self.disconnected.wait()
		return {'type': 'http.disconnect'}

	async def send(
		self,
		message: dict[str, Any],
	) -> None:
		if self.completed:
			raise RuntimeError('ASGI response already completed')
		if message['type'] == 'http.response.start':
			if self.status:
				raise RuntimeError('ASGI response already started')
			self.status = message['status']
		elif message['type'] == 'http.response.body':
			if not self.status:
				raise RuntimeError('ASGI response has not started')
			self.body.extend(message.get('body', b''))
			if not message.get('more_body', False):
				self.completed = True
				self.disconnected.set()
		else:
			raise RuntimeError(f"Unexpected ASGI response event: {message['type']}")
		return

	async def request(
		self,
		app: ASGIApp,
	) -> None:
		self.received = False
		self.status = 0
		self.body.clear()
		self.completed = False
		self.disconnected = Event()
		try:
			await app(self.scope.copy(), self.receive, self.send)
		finally:
			self.disconnected.set()
		if self.status != 200 or self.body != b'ok' or not self.completed:
			raise RuntimeError(f'Unexpected ASGI response: {self.status}, {bytes(self.body)!r}, complete={self.completed}')
		return


class Client:
	def __init__(
		self,
		path: str,
	):
		self.environ: dict[str, Any] = {}
		setup_testing_defaults(self.environ)
		self.environ['REQUEST_METHOD'] = 'GET'
		self.environ['PATH_INFO'] = path
		self.environ['SERVER_PROTOCOL'] = 'HTTP/1.1'
		self.status = ''
		self.body = bytearray()
		return

	def write(
		self,
		data: bytes,
	) -> None:
		self.body.extend(data)
		return

	def start_response(
		self,
		status: str,
		headers: list[tuple[str, str]],
		exc_info: Optional[tuple[type[BaseException], BaseException, TracebackType]] = None,
	) -> Callable[[bytes], None]:
		if exc_info is not None:
			raise exc_info[1].with_traceback(exc_info[2])
		self.status = status
		return self.write

	def request(
		self,
		app: WSGIApp,
	) -> None:
		self.status = ''
		self.body.clear()
		environ: dict[str, Any] = self.environ.copy()
		environ['wsgi.input'] = BytesIO()
		result: Iterable[bytes] = app(environ, self.start_response)
		try:
			for chunk in result:
				self.write(chunk)
		finally:
			close = getattr(result, 'close', None)
			if close is not None:
				close()
		if not self.status.startswith('200 ') or self.body != b'ok':
			raise RuntimeError(f'Unexpected WSGI response: {self.status}, {bytes(self.body)!r}')
		return


def pure_wsgi(
	environ: dict[str, Any],
	start_response: Callable[..., Callable[[bytes], None]],
) -> Iterable[bytes]:
	start_response(
		'200 OK',
		[('Content-Type', 'text/plain')],
	)
	return (b'ok',)


async def pure_asgi(
	scope: dict[str, Any],
	receive: Callable[[], Awaitable[dict[str, Any]]],
	send: Callable[[dict[str, Any]], Awaitable[None]],
) -> None:
	await send({'type': 'http.response.start', 'status': 200, 'headers': [(b'content-type', b'text/plain')]})
	await send({'type': 'http.response.body', 'body': b'ok'})
	return


def flask_response() -> tuple[bytes, int, dict[str, str]]:
	return (
		b'ok',
		200,
		{'Content-Type': 'text/plain'},
	)


def flask_parameter_response(value: str) -> tuple[bytes, int, dict[str, str]]:
	return flask_response()


def optional_flask(
	count: int,
	parameter: bool = False,
) -> Optional[WSGIApp]:
	try:
		from flask import Flask
	except ModuleNotFoundError as error:
		if error.name != 'flask':
			raise
		return None
	app = Flask(__name__, static_folder=None)
	for index in range(count):
		path: str = '/route/<value>' if parameter else f'/route/{index}'
		app.add_url_rule(path, endpoint=f'route{index}', view_func=flask_parameter_response if parameter else flask_response)
	return app


def optional_falcon(
	count: int,
	parameter: bool = False,
) -> Optional[WSGIApp]:
	try:
		from falcon import App
	except ModuleNotFoundError as error:
		if error.name != 'falcon':
			raise
		return None
	app = App()
	handler: FalconHandler = FalconHandler()
	for index in range(count):
		path: str = '/route/{value}' if parameter else f'/route/{index}'
		app.add_route(path, handler)
	return app


async def asgi_response() -> str:
	return 'ok'


async def asgi_parameter_response(value: str) -> str:
	return 'ok'


def optional_fastapi(
	count: int,
	parameter: bool = False,
) -> Optional[ASGIApp]:
	try:
		from fastapi import FastAPI
		from fastapi.responses import PlainTextResponse
	except ModuleNotFoundError as error:
		if error.name != 'fastapi':
			raise
		return None
	app = FastAPI(openapi_url=None)
	for index in range(count):
		path: str = '/route/{value}' if parameter else f'/route/{index}'
		app.add_api_route(path, asgi_parameter_response if parameter else asgi_response, methods=['GET'], response_class=PlainTextResponse)
	return app


def optional_litestar(
	count: int,
	parameter: bool = False,
) -> Optional[ASGIApp]:
	try:
		from litestar import (
			Litestar,
			get,
		)
	except ModuleNotFoundError as error:
		if error.name != 'litestar':
			raise
		return None
	paths: list[str] = ['/route/{value:str}'] if parameter else [f'/route/{index}' for index in range(count)]
	app = Litestar(route_handlers=[get(paths)(asgi_parameter_response if parameter else asgi_response)], openapi_config=None)
	return app


def redstar(
	count: int,
	*,
	parameter: bool = False,
) -> Application:
	app: Application = Application()
	for index in range(count):
		path = '/route/:value' if parameter else f'/route/{index}'
		handler: type[RequestRunner] = type(
			f'BenchmarkHandler{index}',
			(Handler,),
			{},
			method='GET',
			url=path,
		)
		app.add(handler)
	app.start()
	return app


def measure(
	name: str,
	app: WSGIApp,
	path: str,
	warmup: int,
	iterations: int,
	rounds: int,
) -> None:
	client: Client = Client(path)
	for _ in range(warmup):
		client.request(app)
	durations: list[float] = []
	for _ in range(rounds):
		started: int = perf_counter_ns()
		for _ in range(iterations):
			client.request(app)
		durations.append((perf_counter_ns() - started) / iterations)
	nanoseconds: float = median(durations)
	print(f'{name:30} {nanoseconds / 1000:10.2f} µs/request {1_000_000_000 / nanoseconds:12.0f} req/s')
	return


def positive_integer(value: str) -> int:
	try:
		result: int = int(value)
	except ValueError as error:
		raise ArgumentTypeError('Expected a positive integer') from error
	if result <= 0:
		raise ArgumentTypeError('Expected a positive integer')
	return result


async def measure_asgi(
	name: str,
	app: ASGIApp,
	path: str,
	warmup: int,
	iterations: int,
	rounds: int,
) -> None:
	client: ASGIClient = ASGIClient(path)
	for _ in range(warmup):
		await client.request(app)
	durations: list[float] = []
	for _ in range(rounds):
		started: int = perf_counter_ns()
		for _ in range(iterations):
			await client.request(app)
		durations.append((perf_counter_ns() - started) / iterations)
	nanoseconds: float = median(durations)
	print(f'{name:30} {nanoseconds / 1000:10.2f} µs/request {1_000_000_000 / nanoseconds:12.0f} req/s')
	return


async def compare_asgi(
	warmup: int,
	iterations: int,
	rounds: int,
) -> None:
	await measure_asgi('Pure ASGI', pure_asgi, '/route/0', warmup, iterations, rounds)
	for name, factory in (
		('FastAPI ASGI', optional_fastapi),
		('Litestar ASGI', optional_litestar),
	):
		for count, parameter in ((1, False), (200, False), (1000, False), (1, True)):
			comparison: Optional[ASGIApp] = factory(count, parameter)
			if comparison is None:
				print(f'{name}: skipped (not installed)')
				break
			if parameter:
				await measure_asgi(f'{name} parameter route', comparison, '/route/example', warmup, iterations, rounds)
			else:
				await measure_asgi(f'{name} {count} routes first', comparison, '/route/0', warmup, iterations, rounds)
				if count > 1:
					await measure_asgi(f'{name} {count} routes last', comparison, f'/route/{count - 1}', warmup, iterations, rounds)
	return


def main() -> None:
	parser: ArgumentParser = ArgumentParser(description='Measure direct WSGI and ASGI calls without a server or sockets.')
	parser.add_argument('--warmup', type=positive_integer, default=1000)
	parser.add_argument('--iterations', type=positive_integer, default=10000)
	parser.add_argument('--rounds', type=positive_integer, default=3)
	args = parser.parse_args()
	previous_disable: int = root.manager.disable
	disable(CRITICAL)
	try:
		print(f'Python: {python_version()} | OS: {platform()}')
		print(f'Warmup: {args.warmup} | Iterations: {args.iterations} | Rounds: {args.rounds} | Statistic: median')
		measure('Pure WSGI', pure_wsgi, '/route/0', args.warmup, args.iterations, args.rounds)
		for count in (1, 200, 1000):
			app: Application = redstar(count)
			try:
				wsgi: WSGIApplication = WSGIApplication(app)
				measure(f'RedStar {count} routes first', wsgi, '/route/0', args.warmup, args.iterations, args.rounds)
				if count > 1:
					measure(f'RedStar {count} routes last', wsgi, f'/route/{count - 1}', args.warmup, args.iterations, args.rounds)
			finally:
				app.stop()
		app = redstar(1, parameter=True)
		try:
			measure('RedStar parameter route', WSGIApplication(app), '/route/example', args.warmup, args.iterations, args.rounds)
		finally:
			app.stop()
		for name, factory in (
			('Flask', optional_flask),
			('Falcon', optional_falcon),
		):
			for count, parameter in ((1, False), (200, False), (1000, False), (1, True)):
				comparison: Optional[WSGIApp] = factory(count, parameter)
				if comparison is None:
					print(f'{name}: skipped (not installed)')
					break
				if parameter:
					measure(f'{name} parameter route', comparison, '/route/example', args.warmup, args.iterations, args.rounds)
				else:
					measure(f'{name} {count} routes first', comparison, '/route/0', args.warmup, args.iterations, args.rounds)
					if count > 1:
						measure(f'{name} {count} routes last', comparison, f'/route/{count - 1}', args.warmup, args.iterations, args.rounds)
		run(compare_asgi(args.warmup, args.iterations, args.rounds))
	finally:
		disable(previous_disable)
	return


if __name__ == '__main__':
	main()
