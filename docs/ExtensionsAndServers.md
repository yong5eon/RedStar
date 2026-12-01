# 확장과 서버 어댑터

[← 매뉴얼 목차](./README.md)

[English](./ExtensionsAndServers.en.md)

확장은 애플리케이션 시작 때 라우트를 등록하거나 외부 자원을 준비하고, 종료 때 정리할 수 있는 재사용 가능한 구성 요소입니다. 서버 adapter는 같은 `Application`을 서로 다른 HTTP 서버에서 실행하는 연결 계층입니다.

## 기본 제공 확장

확장은 `Application(exts=(...))`에 순서가 있는 인스턴스 시퀀스로 전달합니다. 앱이 시작될 때 확장이 시작되고, 종료될 때 시작 순서의 역순으로 정리됩니다.

| 확장 | 용도 |
| --- | --- |
| `Ping` | 간단한 health check 응답 |
| `Status` | 브라우저에서 볼 수 있는 상태 페이지 |
| `Metrics` | 요청 처리 횟수·시간 등 지표 수집 |
| `SpecificationsJSON` | 라우트 선언에서 OpenAPI JSON 문서 제공 |
| `SpecificationsYAML` | 같은 OpenAPI 문서를 YAML 형식으로 제공 |
| `Swagger` | 지정한 OpenAPI 문서를 탐색할 UI 제공 |
| `Scalar` | 지정한 OpenAPI 문서의 탐색 및 API 테스트 UI 제공 |
| `File` | 정해진 파일 또는 리소스 응답 |
| `FileSystem` | 파일 시스템을 통한 파일 응답 라우트 제공 |

필요한 확장만 선택해 등록합니다.

```python
from RedStar import Application
from RedStar.Extensions import (
  Metrics,
  Ping,
  SpecificationsJSON,
  SpecificationsYAML,
  Swagger,
  Scalar,
)


application = Application(exts=(
  Metrics('/metrics'),
  Ping('/ping'),
  SpecificationsJSON('/api/doc/json', title='Example API'),
  SpecificationsYAML('/api/doc/yaml', title='Example API'),
  Swagger('/swagger', spec_uri='/api/doc/json'),
  Scalar('/scalar', spec_uri='/api/doc/yaml'),
))
```

`SpecificationsJSON`과 `SpecificationsYAML`은 기본적으로 같은 OpenAPI 3.1 문서를 각각 `application/json`과 `application/yaml`로 제공합니다. `Swagger`는 지정한 `spec_uri`에서 문서를 가져오므로 그 경로에 두 확장 중 하나를 등록하세요. 기존 `Specifications` 사용은 `SpecificationsJSON`으로 바꾸거나 YAML 응답이 필요하면 `SpecificationsYAML`을 사용하세요. 명세의 정확도는 handler의 `summary`, `description`, `tags`, 입력 콘텐츠와 응답 정의에 달려 있습니다. 운영에서 상태·지표·문서 endpoint에 대한 접근을 제한해야 하는지 검토하세요.

`Scalar`도 `/`로 시작하는 동일 출처의 `spec_uri`를 지정해 JSON 또는 YAML 문서를 표시하고 API 요청을 테스트합니다. 브라우저에서 `/scalar`를 열어 문서의 operation을 선택하세요. Scalar UI는 CDN에서 로드하므로 인터넷 연결이 필요하며, 보안 정책상 테스트 요청도 동일 출처로 제한됩니다.

## OpenAPI 버전 선택과 3.2 선언

OpenAPI 버전은 문서 생성기로 선택합니다. 기존 호출은 계속 3.1을 사용하며, 3.2 기능이 필요할 때 `Specifications32` 인스턴스를 JSON 또는 YAML 확장에 전달합니다.

```python
from RedStar.Extensions import (
  Specifications32,
  SpecificationsJSON,
  SpecificationsYAML,
)


json_specification = SpecificationsJSON(
  '/openapi.json',
  specification=Specifications32(),
)
yaml_specification = SpecificationsYAML(
  '/openapi.yaml',
  specification=Specifications32(),
)
```

`Specifications31`과 `Specifications32`는 문서 형식과 operation 의미를 선택합니다. `QUERY`는 3.2에서 고정 `query` operation으로 생성되며, `LINK` 같은 사용자 정의 메서드는 해당 Path Item의 `additionalOperations`에 들어갑니다. 3.1은 기존 사용자 정의 메서드 표현인 `x-redstar-operations`를 유지합니다.

### 전체 query string

기존 `QueryString` 선언은 계속 각 key를 별도의 `in: query` parameter로 만듭니다. 전체 query string을 하나의 content 기반 parameter로 표현하려면 새 `name`과 `content`를 함께 지정하세요. RedStar는 요청 query를 `application/x-www-form-urlencoded` 규칙으로 파싱해 `request.qs`를 검증하므로 이 선언도 해당 media type만 받습니다.

```python
from RedStar import Content, QueryString
from RedStar.Descriptor import Integer, Object, Properties
from RedStar.Validator.Patterns import ToInteger


filters = QueryString(
  {'limit': ToInteger()},
  requires='limit',
  name='filters',
  content=Content(
    'application/x-www-form-urlencoded',
    Object(properties=Properties(limit=Integer())),
  ),
)
```

`content`의 schema는 기존 `QueryString` validator와 일치하게 유지하세요. 이름과 content가 짝을 이루지 않거나 다른 media type을 사용하면 선언이 거부됩니다. 이 parameter는 OpenAPI 3.2에서만 표현할 수 있으므로 3.1 generator는 조용히 생략하지 않고 오류를 냅니다.

### 순차 본문과 discriminator

`Content.item_schema`는 각 순차 항목의 schema를 선언합니다. 지원 media type은 `text/event-stream`, `application/jsonl`, `application/json-seq`, `multipart/mixed`입니다. `Body`와 `ResponseSpecification`에서 같은 `Content` 모델을 사용하므로 요청과 응답에 각각 선언할 수 있고, `Schema`로 이름을 지정하면 `components/schemas` 참조를 생성합니다.

```python
from RedStar import Body, Content, ResponseSpecification
from RedStar.Descriptor import Integer, Object, Properties, Schema
from RedStar.IO.Readers import StreamContentReader


request_body = Body(
  StreamContentReader(),
  content=Content(
    'application/jsonl',
    item_schema=Schema(
      'Event',
      Object(properties=Properties(id=Integer())),
    ),
  ),
)
response = ResponseSpecification(
  200,
  'Event stream',
  Content(
    'text/event-stream',
    item_schema=Object(properties=Properties(id=Integer())),
  ),
)
```

`item_encoding`과 `prefix_encoding`은 multipart content에서만 사용하며 `item_schema` 또는 배열 schema가 필요합니다. 전자는 인코딩 객체 하나를, 후자는 위치별 인코딩 객체의 시퀀스를 받습니다. `multipart/form-data`의 배열 schema에서도 사용할 수 있습니다.

`OneOf`는 `discriminator` 문자열을 OpenAPI `propertyName`으로 변환하고 `mapping`과 3.2 전용 `default_mapping`을 지원합니다. 기본 schema와 named schema는 기존 `Descriptor` 선언으로 제공하며, 3.1에서 `default_mapping`을 지정하면 오류가 발생합니다.

| OpenAPI 3.2 변경 | RedStar 지원 범위 |
| --- | --- |
| `QUERY`, `additionalOperations` | 지원 |
| `querystring` | `application/x-www-form-urlencoded` content로 지원 |
| 순차 `itemSchema` | 위에 열거한 네 가지 media type에서 지원 |
| `itemEncoding`, `prefixEncoding` | multipart content에서 schema 조건을 검사해 지원 |
| discriminator `mapping`, `defaultMapping` | 지원. `default_mapping`은 3.2에서만 허용 |
| Tag/Server 메타데이터, 일반 cookie parameter | 대응하는 공개 선언이 없어 제외 |
| OAuth2 device authorization·metadata, 확장 Example Object, `$self` | 대응하는 공개 선언이 없어 제외 |
| HTTP chunked framing, WebSocket, 사용자 정의 sequential media type | 이슈 범위에서 제외 |

확장 인스턴스는 하나의 `Application`에만 등록할 수 있습니다. 여러 애플리케이션에서 같은 인스턴스를 공유하지 말고 각 앱마다 새 인스턴스를 만드세요. 사용자 정의 확장은 `Extension` 계약을 구현하고 요청, 응답, 오류 및 시작·정리 훅을 제공할 수 있습니다.

## 모듈에서 handler 등록

`Application.load(mod=...)` 또는 `Application.load(path=...)`는 로드한 모듈의 구체 `RequestRunner` 하위 클래스를 찾아 등록합니다. 애플리케이션 코드와 handler 모듈을 분리하면 등록 목록이 한 파일에 집중되지 않습니다.

```python
from RedStar import Application


application = Application()
application.load(mod='myapp.handlers')
```

실행 시 해당 모듈을 import할 수 있어야 하며, 모듈에서 정의한 handler는 유효한 `method`와 `url`을 가져야 합니다. 발견되지 않은 handler나 중복 route는 자동으로 무시되지 않고 등록 과정에서 오류가 발생합니다.

## 서버 선택

기본 Python adapter는 외부 서버 패키지 없이 사용할 수 있습니다.

```python
from RedStar.Adapter.Implements.Python import Server

server = Server('127.0.0.1', 8000, application)
server.run()
```

| Adapter | 설치 | 동작과 주의사항 |
| --- | --- | --- |
| Python | 기본 설치 | 표준 라이브러리의 threaded HTTP 서버 사용. 개발·기본 실행에 적합 |
| Gunicorn | `py-wsgi-redstar[Gunicorn]` | POSIX 플랫폼용. Windows에서는 실행 불가하며 Linux 또는 WSL 필요 |
| Uvicorn | `py-wsgi-redstar[Uvicorn]` | `a2wsgi` 경계를 통해 동기 앱 실행. 앱 인스턴스 설정은 `workers=1`, `reload=False`로 제한 |

Gunicorn adapter는 `host`, `port`, `workers`, `worker_class`와 추가 Gunicorn 옵션을 받습니다. Windows에서는 실행 시 오류를 내므로 native Windows 환경에서 Gunicorn 실행을 시도하지 마세요.

Uvicorn adapter는 `wsgi_workers`와 `send_queue_size`를 제공하며 두 값은 양수여야 합니다. `workers`를 1보다 크게 설정하거나 `reload=True`를 사용할 수 없습니다. adapter가 WebSocket framing을 관리하므로 Uvicorn의 `ws` 관련 옵션을 직접 넘기지 말고 handler의 `WebSocket` 설정을 사용하세요.

`wsgi_workers`는 동기 애플리케이션을 수행하는 adapter 내부 작업자 수이며, Uvicorn 프로세스 worker 수와 다릅니다. 프로세스 수를 늘리고 싶다면 애플리케이션 상태 공유, startup/cleanup 실행 횟수, extension 인스턴스의 프로세스별 생성 여부를 포함해 배포 구성을 검토하세요. 이 adapter는 한 `Application` 인스턴스를 여러 Uvicorn worker에서 공유하는 설정을 허용하지 않습니다.

## 서버 시작·종료

서버 adapter는 애플리케이션 시작과 정지를 호출합니다. 애플리케이션 시작 시 사용자 startup 훅 다음 확장이 순서대로 시작되며, 종료 시 확장은 역순으로 정리된 뒤 애플리케이션 cleanup 훅이 실행됩니다.

```mermaid
flowchart TD
  A[서버 시작] --> B[Application startup 훅]
  B --> C[Extension 시작 1..N]
  C --> D[요청 처리]
  D --> E[Extension 정리 N..1]
  E --> F[Application cleanup 훅]
  F --> G[서버 종료]
```

자세한 생명주기와 정상 요청·응답 훅 순서는 [애플리케이션 생명주기](./Lifecycle.md)를, 오류 훅과 예외 처리는 [오류 처리](./ErrorHandling.md)를 참고하세요.
