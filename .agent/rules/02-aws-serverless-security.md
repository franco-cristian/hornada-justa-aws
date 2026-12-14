# Regla 02 — Seguridad AWS Serverless y Resiliencia en `us-east-2`

Esta regla gobierna toda la infraestructura IaC (`infra/`), integraciones AWS (`backend/src/infrastructure/`) y despliegues del proyecto.

## 1. Región Única Obligatoria

- Todos los recursos AWS (S3, SageMaker Model/EndpointConfig/Endpoint, Bedrock Converse API, DynamoDB, Lambda, API Gateway, CloudWatch Logs, Amplify) deben operar exclusivamente en **`us-east-2` (US East - Ohio)**.
- Prohibido hardcodear otra región o mezclar endpoints entre regiones.

## 2. IAM de Mínimo Privilegio

- Cada función Lambda debe tener un rol o política específica acotada únicamente a las acciones requeridas.
- **PROHIBIDO** usar `Resource: "*"` en permisos de S3, DynamoDB, SageMaker o Bedrock cuando el ARN del recurso o familia de modelos pueda acotarse explícitamente:
  - S3: `arn:aws:s3:::<bucket-name>/*` (solo `s3:GetObject` si solo lee artefactos).
  - DynamoDB: `arn:aws:dynamodb:us-east-2:<account>:table/<table-name>` (solo acciones CRUD necesarias).
  - SageMaker: `arn:aws:sagemaker:us-east-2:<account>:endpoint/<endpoint-name>` (`sagemaker:InvokeEndpoint`).
  - Bedrock: acotado a `bedrock:InvokeModel` / Converse sobre el ARN del modelo o perfil de inferencia configurado en `us-east-2`.
- En CloudWatch Logs y políticas administradas, evitar `AdministratorAccess` o wildcards amplios como `sagemaker:*`, `dynamodb:*`, `bedrock:*`.

## 3. Cero Credenciales y Secretos en el Repositorio

- **PROHIBIDO** escribir `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_SESSION_TOKEN`, contraseñas, API keys o identificadores sensibles en código, tests, YAML, Markdown o comentarios.
- Todo archivo `.env`, `.env.local`, `.env.*.local` y credenciales locales debe permanecer en `.gitignore`. Solo `.env.example` con placeholders seguros puede existir en el repositorio.
- Las aplicaciones en AWS obtienen credenciales exclusivamente vía **IAM Role** en tiempo de ejecución; localmente mediante perfiles nombrados de AWS CLI / SSO fuera del repo.

## 4. Observabilidad Estructurada sin PII

- Todos los logs de Lambda y scripts deben emitirse en formato **JSON estructurado** (una línea por evento) incluyendo:
  - `timestamp`, `level`, `service`, `correlation_id`, `operation`, `duration_ms`, `status`.
- **PROHIBIDO** registrar PII (nombres personales reales, correos, teléfonos, direcciones, tokens de autorización) o dumps completos de credenciales/headers sensibles en logs o respuestas de error.
- Las respuestas de error HTTP hacia el cliente nunca deben exponer stack traces internos ni detalles de infraestructura AWS; deben devolver formato RFC 7807 seguro con `correlation_id` para trazabilidad.

## 5. Resiliencia: Circuit Breaker, Timeouts y Fallbacks

- **Amazon Bedrock (Converse API):**
  - Implementar patrón **Circuit Breaker / Graceful Fallback obligatorio**: timeout explícito de lectura/conexión, máximo acotado de reintentos y captura de excepciones (`ClientError`, `ThrottlingException`, JSON inválido o violación de fidelidad numérica).
  - Si Bedrock falla, tarda demasiado o altera cualquier cifra calculada por `NewsvendorOptimizer`, el adaptador debe devolver automáticamente una **narrativa determinista en español** generada a partir de plantillas seguras con los valores exactos del dominio, sin degradar el endpoint a 500.
- **Amazon SageMaker Serverless Inference:**
  - Configurar explícitamente `connect_timeout` y `read_timeout` considerando posibles *cold starts* de SageMaker Serverless (ej. timeout de lectura suficiente para arranque en frío, sin exceder el timeout de API Gateway HTTP API de 29s/30s).
  - Validar en el adaptador que los cuantiles retornados estén completos, finitos, no negativos y ordenados monotónicamente antes de pasarlos al dominio.
- **CORS Estricto:**
  - API Gateway HTTP API debe configurar orígenes permitidos explícitos (dominio de Amplify + `localhost` en desarrollo según parámetro de SAM), evitando políticas permisivas inseguras en producción cuando se conozca el origen.
