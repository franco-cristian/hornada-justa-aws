---
name: aws-serverless-backend
description: Especialista en backend Python 3.11 con Arquitectura Hexagonal (Ports & Adapters) para AWS Lambda y API Gateway HTTP API en us-east-2. Cubre dominio puro NewsvendorOptimizer, casos de uso con Pydantic v2, adaptadores SageMaker/Bedrock/DynamoDB/S3, DI Container y errores RFC 7807.
---

# Skill: `aws-serverless-backend`

## Cuándo usar

Activa esta skill siempre que trabajes en `backend/` o `contracts/` para:
- Modelar entidades, value objects o lógica de optimización en `backend/src/domain/`.
- Definir puertos (`Protocol`), DTOs Pydantic v2 y casos de uso en `backend/src/application/`.
- Implementar adaptadores AWS (`SageMakerServerlessAdapter`, `BedrockConverseAdapter`, `DynamoDBDecisionRepository`, `S3BacktestLoader`) y el `Container` de DI en `backend/src/infrastructure/`.
- Crear handlers HTTP para API Gateway en `backend/src/interfaces/http/`.
- Escribir pruebas unitarias e integración local en `backend/tests/`.

---

## Estándares obligatorios

1. **Pureza del Dominio y Aplicación:**
   - `domain/` y `application/` **nunca** importan `boto3`, `botocore`, `os.environ` ni clientes HTTP.
   - Toda dependencia externa se declara como `typing.Protocol` en `application/ports/` y se inyecta por constructor en cada caso de uso.
2. **Núcleo Matemático Determinista (`NewsvendorOptimizer`):**
   - Entidades inmutables (`@dataclass(frozen=True)`):
     - `ProductionContext`: `product_id`, `target_date`, `unit_price` ($p$), `unit_cost` ($c$), `salvage_value` ($s$, por defecto $0 \le s < c$), `stockout_penalty` ($b \ge 0$ opcional), `batch_size` ($\ge 1$).
     - `QuantileForecast`: mapa validado e invariante de cuantiles `P10`..`P90` ($P10 \le P20 \le \dots \le P90$, todos $\ge 0$).
     - `OptimizationDecision`: `optimal_quantity` ($q^*$), `critical_ratio` ($CR$), `underage_cost` ($c_u$), `overage_cost` ($c_o$), `expected_waste_units`, `stockout_probability`, `expected_profit`, `baseline_naive_quantity`, `estimated_savings`, `policy_name`.
   - Fórmula económica exacta:
     - Costo de faltante (*underage*): $c_u = (p - c) + b$
     - Costo de sobrante (*overage*): $c_o = c - s$
     - Validación estricta: $c_u > 0$ y $c_o > 0$ (si $s \ge c$ o $p \le c$ inválido según reglas de negocio, lanzar excepción de dominio explícita).
     - Razón crítica: $CR = \frac{c_u}{c_u + c_o} \in (0, 1)$.
     - **Interpolación lineal entre cuantiles:** mapear $CR$ sobre la grilla `[0.10, ..., 0.90]` interpolando linealmente entre los cuantiles adyacentes (con manejo explícito y documentado en extremos $CR < 0.10$ o $CR > 0.90$), seguido de redondeo/ajuste al múltiplo de `batch_size` si aplica.
   - **Strategy Pattern** para políticas (`OptimizationPolicy` Protocol): p. ej. `NewsvendorCriticalRatioPolicy`, `ConservativeWasteCapPolicy`, `BaselineNaivePolicy`.
3. **Capa de Aplicación (`application/`):**
   - DTOs con **Pydantic v2** (`ConfigDict(frozen=True)`).
   - Puertos requeridos: `QuantileInferencePort`, `CopilotNarratorPort`, `DecisionRepositoryPort`, `BacktestReportPort`.
   - Casos de uso requeridos:
     - `GenerateDecisionUseCase`
     - `SimulateWhatIfUseCase`
     - `GetBacktestReportUseCase`
     - `ListDecisionHistoryUseCase`
4. **Capa de Infraestructura (`infrastructure/`):**
   - `SageMakerServerlessAdapter`: invoca `sagemaker-runtime` en `us-east-2` con timeouts explícitos para *cold starts* y validación estricta de respuesta.
   - `BedrockConverseAdapter`: usa Bedrock `converse` en `us-east-2` con Circuit Breaker, validador post-respuesta y **fallback determinista** obligatorio.
   - `DynamoDBDecisionRepository`: diseño **Single-Table** (`PK`, `SK`, índices GSI si es necesario para ordenar historial por fecha/producto), conversión explícita `float <-> Decimal` confinada al adaptador.
   - `S3BacktestLoader`: carga y cachea en memoria de Lambda el reporte JSON precalculado desde S3.
   - `Container`: composición centralizada de settings y adaptadores (singleton reutilizable entre invocaciones calientes de Lambda).
5. **Interfaces HTTP (`interfaces/http/`):**
   - Handlers finos por endpoint: extraen `correlation_id`, validan input con Pydantic v2, llaman al caso de uso y retornan JSON + headers CORS estrictos.
   - Manejo uniforme de errores según **RFC 7807** (`application/problem+json`: `type`, `title`, `status`, `detail`, `instance`, `correlation_id`).

---

## Patrones de diseño

- **Hexagonal (Ports & Adapters)** + **Dependency Injection Container**.
- **Strategy Pattern** en `domain/policies.py` para desacoplar la regla de selección de cantidad óptima.
- **Repository Pattern** con Single-Table Design en DynamoDB (`PK = PRODUCT#<id>` o `TENANT#default`, `SK = DECISION#<iso_date>#<decision_id>`).
- **Problem Details (RFC 7807)** centralizado en un decorador o middleware ligero de handler Lambda.

---

## Checklist de verificación

- [ ] `domain/` y `application/` no contienen imports de `boto3`, `botocore` ni `os.environ`.
- [ ] `NewsvendorOptimizer` calcula $c_u$, $c_o$, $CR = c_u / (c_u + c_o)$, soporta valor de recupero $s$ e interpola linealmente entre cuantiles.
- [ ] Todos los casos de uso (`GenerateDecisionUseCase`, `SimulateWhatIfUseCase`, `GetBacktestReportUseCase`, `ListDecisionHistoryUseCase`) reciben puertos por inyección de dependencias.
- [ ] Errores de validación, dominio y adaptadores se traducen uniformemente a RFC 7807 con `correlation_id` y sin stack traces ni PII.
- [ ] `pytest`, `mypy` y `ruff` pasan al 100% con fakes en memoria antes de pasar a IaC/despliegue.
