from typing import (
	Any,
	Awaitable,
	Callable,
	Iterable,
)
from unittest import (
	IsolatedAsyncioTestCase,
	TestCase,
)

from wsgi import (
	ASGIClient,
	Client,
	optional_falcon,
	optional_fastapi,
	optional_flask,
	optional_litestar,
	pure_asgi,
)

__all__ = ()


def valid_response(
	environ: dict[str, Any],
	start_response: Callable[..., Callable[[bytes], None]],
) -> Iterable[bytes]:
	write: Callable[[bytes], None] = start_response('200 OK', [('Content-Type', 'text/plain')])
	write(b'o')
	return (b'k',)


def error_response(
	environ: dict[str, Any],
	start_response: Callable[..., Callable[[bytes], None]],
) -> Iterable[bytes]:
	start_response('500 Internal Server Error', [('Content-Type', 'text/plain')])
	return (b'ok',)


def incorrect_body(
	environ: dict[str, Any],
	start_response: Callable[..., Callable[[bytes], None]],
) -> Iterable[bytes]:
	start_response('200 OK', [('Content-Type', 'text/plain')])
	return (b'wrong',)


class BenchmarkClientTests(TestCase):
	def test_consumes_write_and_iterable(self) -> None:
		client: Client = Client('/route/0')
		client.request(valid_response)
		return

	def test_rejects_unsuccessful_or_incorrect_response(self) -> None:
		client: Client = Client('/route/0')
		for app in (
			error_response,
			incorrect_body,
		):
			with self.subTest(app=app.__name__):
				with self.assertRaises(RuntimeError):
					client.request(app)
		return


async def valid_asgi(
	scope: dict[str, Any],
	receive: Callable[[], Awaitable[dict[str, Any]]],
	send: Callable[[dict[str, Any]], Awaitable[None]],
) -> None:
	await send({'type': 'http.response.start', 'status': 200, 'headers': []})
	await send({'type': 'http.response.body', 'body': b'o', 'more_body': True})
	await send({'type': 'http.response.body', 'body': b'k'})
	return


async def incomplete_asgi(
	scope: dict[str, Any],
	receive: Callable[[], Awaitable[dict[str, Any]]],
	send: Callable[[dict[str, Any]], Awaitable[None]],
) -> None:
	await send({'type': 'http.response.start', 'status': 200, 'headers': []})
	await send({'type': 'http.response.body', 'body': b'ok', 'more_body': True})
	return


async def error_asgi(
	scope: dict[str, Any],
	receive: Callable[[], Awaitable[dict[str, Any]]],
	send: Callable[[dict[str, Any]], Awaitable[None]],
) -> None:
	await send({'type': 'http.response.start', 'status': 500, 'headers': []})
	await send({'type': 'http.response.body', 'body': b'ok'})
	return


class ASGIBenchmarkClientTests(IsolatedAsyncioTestCase):
	async def test_pure_asgi_baseline(self) -> None:
		client: ASGIClient = ASGIClient('/route/0')
		await client.request(pure_asgi)
		return

	async def test_consumes_response_chunks(self) -> None:
		client: ASGIClient = ASGIClient('/route/0')
		await client.request(valid_asgi)
		return

	async def test_rejects_incomplete_response(self) -> None:
		client: ASGIClient = ASGIClient('/route/0')
		with self.assertRaises(RuntimeError):
			await client.request(incomplete_asgi)
		return

	async def test_rejects_error_response(self) -> None:
		client: ASGIClient = ASGIClient('/route/0')
		with self.assertRaises(RuntimeError):
			await client.request(error_asgi)
		return


class ComparisonRoutesTests(TestCase):
	def test_wsgi_comparison_routes(self) -> None:
		for factory in (optional_flask, optional_falcon):
			with self.subTest(framework=factory.__name__):
				app = factory(3)
				if app is None:
					self.skipTest(f'{factory.__name__} is not installed')
				Client('/route/0').request(app)
				Client('/route/2').request(app)
				parameter_app = factory(1, True)
				if parameter_app is None:
					self.fail(f'{factory.__name__} became unavailable')
				Client('/route/example').request(parameter_app)
		return


class ASGIComparisonRoutesTests(IsolatedAsyncioTestCase):
	async def test_asgi_comparison_routes(self) -> None:
		for factory in (optional_fastapi, optional_litestar):
			with self.subTest(framework=factory.__name__):
				app = factory(3)
				if app is None:
					self.skipTest(f'{factory.__name__} is not installed')
				await ASGIClient('/route/0').request(app)
				await ASGIClient('/route/2').request(app)
				parameter_app = factory(1, True)
				if parameter_app is None:
					self.fail(f'{factory.__name__} became unavailable')
				await ASGIClient('/route/example').request(parameter_app)
		return
