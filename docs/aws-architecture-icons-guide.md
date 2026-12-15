# Guía de Íconos Oficiales AWS Architecture & Casos de Uso Clave

Esta guía mapea cada componente desplegado de **Hornada Justa (BakeOps AI)** en `us-east-2` con su ícono oficial del catálogo **AWS Architecture Icons** (para diapositivas, arquitectura visual o Lucidchart/Draw.io), junto con los 4 flujos clave de negocio.

---

## 1. Equivalencias Oficiales de Íconos AWS (`us-east-2`)

| Capa | Recurso Real en el Proyecto | Ícono Oficial AWS Architecture Icons | Categoría Oficial AWS | Detalle de Configuración |
| :--- | :--- | :--- | :--- | :--- |
| **Frontend Hosting** | `hornada-justa-aws.amplify.app` | **AWS Amplify** (`Arch_AWS-Amplify_48`) | Front-end Web & Mobile | Gen 3 SSR (OpenNext) con `output: "standalone"` y validación Zod |
| **API Edge** | `hornada-justa-http-api` | **Amazon API Gateway** (`Arch_Amazon-API-Gateway_48`) | Networking & Content Delivery | HTTP API v2, throttling `5 RPS / 10 Burst`, CORS estricto |
| **Cómputo & Dominio** | `hornada-justa-api` | **AWS Lambda** (`Arch_AWS-Lambda_48`) | Compute | Python 3.11 (`512 MB`, `30s`), Arquitectura Hexagonal, RFC 7807 |
| **Inferencia ML** | `hornada-justa-quantile-endpoint` | **Amazon SageMaker** (`Arch_Amazon-SageMaker_48`) | Machine Learning | Serverless Inference (`2048 MB`, `MaxConcurrency: 5`), zero-pickle NumPy |
| **IA Generativa** | `bedrock-runtime.converse` | **Amazon Bedrock** (`Arch_Amazon-Bedrock_48`) | Machine Learning / GenAI | `zai.glm-4.7-flash` + fallback `deepseek.v3.2`, guardrail numérico |
| **Base de Datos** | `HornadaJustaDecisions` | **Amazon DynamoDB** (`Arch_Amazon-DynamoDB_48`) | Database | Single-Table Design (`PK/SK`, `GSI1`, `GSI2`), `PAY_PER_REQUEST`, PITR |
| **Artefactos & Reportes** | `hornada-justa-ml-<account>-us-east-2` | **Amazon Simple Storage Service (S3)** (`Arch_Amazon-S3_48`) | Storage | Privado AES256, `PublicAccessBlock` total, Lambda limitada a `/reports/*` |
| **IaC, Seguridad & Logs** | Stack `hornada-justa-backend` | **AWS CloudFormation** + **AWS IAM** + **Amazon CloudWatch** | Management & Security | Roles de mínimo privilegio por ARN y logs JSON con `correlation_id` |

---

## 2. Cuatro Casos de Uso Clave de Negocio

### Caso de Uso 1: Cálculo Diario de Producción (`POST /api/v1/decisions`)
- **Actor:** Dueño de panadería o maestro panadero al planificar la jornada siguiente.
- **Flujo:** Selecciona uno de los 5 productos reales del catálogo, verifica o ajusta precio/costo/recupero y estrategia (`Newsvendor Óptimo` o `Guardián de Merma`), y elige su moneda de trabajo (`EUR`, `USD`, `ARS`, `MXN`, `BRL`, `COP`).
- **Resultado:** SageMaker devuelve cuantiles `P10–P90`, el dominio Python calcula la cantidad óptima entera exacta, Bedrock redacta 3 acciones concretas en español neutro (con *fallback* determinista si ocurre cualquier desvío) y DynamoDB persiste la orden auditable.

### Caso de Uso 2: Simulación What-If Instantánea (`POST /api/v1/simulate`)
- **Actor:** Panadero evaluando sensibilidad comercial (ej. aplicar descuento de cierre como valor de recupero o cambiar a política conservadora).
- **Flujo:** Al mover los deslizadores de precio, costo o recupero, la UI dispara una simulación debounced (`250 ms`) enviando los cuantiles ya predichos sin volver a invocar SageMaker ni Bedrock.
- **Resultado:** Recálculo en `< 30 ms` de la cantidad óptima, percentil crítico $q^*$, probabilidad de quiebre y curva de ganancia esperada `P10–P90`. Si cambian precios o moneda, la UI alerta que la guía de Bedrock previa puede regenerarse con 1 clic.

### Caso de Uso 3: Cierre de Jornada y Feedback Loop (`PATCH /api/v1/decisions/{id}/actual`)
- **Actor:** Panadero al finalizar el día en tienda.
- **Flujo:** Ingresa `actual_sold_units` en la pestaña **Historial & Cierre Diario**.
- **Resultado:** El backend valida atómicamente con `ConditionExpression` en DynamoDB que la decisión no esté cerrada previamente (`409 Conflict` si ya cerró), calcula ganancia real, merma real y ahorro efectivo frente a repetir la semana pasada.

### Caso de Uso 4: Auditoría de Valor Real y Transparencia (`GET /api/v1/backtest` + Panel Técnico)
- **Actor:** Gerencia de panadería o jurado técnico de arquitectura AWS.
- **Flujo:** Inspecciona los 56 días de validación *walk-forward* sin *data leakage* (`+1.533,37 €` y `-36,97 %` de merma frente al baseline Naive), junto con el panel colapsable **Transparencia Técnica & Arquitectura AWS** (telemetría en ms, `correlation_id`, vector completo `P10–P90` y factores GBDT).
