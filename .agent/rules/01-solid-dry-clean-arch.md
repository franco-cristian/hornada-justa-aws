# Regla 01 — SOLID, DRY y Arquitectura Hexagonal (Clean Architecture)

Esta regla es de cumplimiento obligatorio para todo código Python en `backend/` y `ml/`, y como guía estructural para `frontend/`.

## 1. Separación Estricta de Capas (`backend/src/`)

La arquitectura del backend sigue **Ports & Adapters (Hexagonal)** con flujo de dependencias estrictamente hacia adentro (`interfaces` → `application` → `domain`; `infrastructure` → `application` / `domain`):

- **`domain/` (Núcleo puro de negocio):**
  - Contiene entidades/value objects inmutables (`@dataclass(frozen=True)`), excepciones de dominio y servicios puros (ej. `NewsvendorOptimizer`, políticas de optimización).
  - **PROHIBIDO** importar `boto3`, `botocore`, `os`, `os.environ`, `pydantic` (preferir dataclasses/tipos estándar puros o mantener Pydantic en `application`), `requests`, `httpx`, `urllib` o cualquier SDK de AWS/HTTP.
  - **PROHIBIDO** realizar I/O (disco, red, reloj del sistema no inyectado, aleatoriedad no determinista).
- **`application/` (Casos de uso y Puertos):**
  - Define los **Puertos** mediante `typing.Protocol` o `abc.ABC` (`QuantileInferencePort`, `CopilotNarratorPort`, `DecisionRepositoryPort`, `BacktestReportPort`).
  - Define DTOs de entrada/salida validados con **Pydantic v2** (`BaseModel`, `ConfigDict(frozen=True)`).
  - Implementa casos de uso (`GenerateDecisionUseCase`, `SimulateWhatIfUseCase`, `GetBacktestReportUseCase`, `ListDecisionHistoryUseCase`).
  - **PROHIBIDO** importar `boto3`, `os.environ` o librerías HTTP/AWS concretas dentro de `application/`.
- **`infrastructure/` (Adaptadores y Cableado):**
  - Implementa los puertos de `application/` usando SDKs reales (`SageMakerServerlessAdapter`, `BedrockConverseAdapter`, `DynamoDBDecisionRepository`, `S3BacktestLoader`).
  - Centraliza la lectura de variables de entorno (ej. `Settings` con Pydantic) y el contenedor de inyección de dependencias (`Container`).
  - Ningún detalle de `boto3` (ej. tipos DynamoDB `Decimal`, `ClientError`, payloads SageMaker) puede filtrarse fuera de `infrastructure/`.
- **`interfaces/http/` (Adaptadores primarios API Gateway):**
  - Handlers finos de AWS Lambda: extraen `correlation_id`, validan payload con DTOs de `application/`, invocan un único caso de uso y serializan la respuesta HTTP (incluyendo errores en formato RFC 7807 `application/problem+json`).
  - **PROHIBIDO** escribir lógica de negocio, cálculos Newsvendor o llamadas directas a `boto3` en los handlers.

## 2. Inyección de Dependencias y Principios SOLID

- **Dependency Inversion (DIP):** Todo caso de uso recibe sus dependencias (puertos) por constructor (`__init__`). Nunca instancia adaptadores concretos internamente.
- **Single Responsibility (SRP):** Un archivo/clase tiene una única razón de cambio. Funciones pequeñas, cohesivas, con retorno temprano (*early return*) y profundidad de anidamiento baja ($\le 3$ niveles).
- **Open/Closed (OCP):** Nuevas políticas de decisión o estrategias de interpolación deben extender interfaces/estrategias sin modificar el núcleo estable.
- **Interface Segregation (ISP):** Puertos específicos y minimalistas; no crear un "port dios" que mezcle inferencia ML, persistencia y narración.
- **DRY:** Prohibido duplicar la fórmula Newsvendor, lógicas de redondeo, cálculo de métricas de ahorro o esquemas de validación entre capas o entre `ml/` y `backend/`. Si un cálculo se usa en evaluación y producción, se abstrae en un módulo compartido o contrato probado.

## 3. Verificación Obligatoria de Dominio

- Todo cambio o nueva funcionalidad en `domain/` o `application/` exige **pruebas unitarias deterministas** (con dobles/fakes en memoria para puertos, sin red ni AWS) ejecutadas y aprobadas antes de dar por terminada la tarea.
- Los tests deben verificar casos normales, casos borde (ej. `c_u == 0`, `c_o == 0`, cuantiles empatados, `salvage_value > 0`, redondeo a unidades enteras) e invariantes matemáticas ($P10 \le P20 \le \dots \le P90$).
