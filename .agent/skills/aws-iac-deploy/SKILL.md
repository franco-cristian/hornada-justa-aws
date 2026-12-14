---
name: aws-iac-deploy
description: Especialista en Infraestructura como Código con AWS SAM (infra/template.yaml) y scripts de despliegue/teardown reproducibles en us-east-2 para S3, SageMaker Serverless Inference (2048 MB, MaxConcurrency 5), DynamoDB PAY_PER_REQUEST, Lambda IAM mínimo privilegio y API Gateway HTTP API.
---

# Skill: `aws-iac-deploy`

## Cuándo usar

Activa esta skill siempre que trabajes en `infra/` o en automatización de despliegue AWS para:
- Crear o actualizar `infra/template.yaml` (AWS SAM / CloudFormation).
- Configurar parámetros, recursos, roles IAM y outputs para `us-east-2`.
- Escribir scripts reproducibles de build, empaquetado, deploy, carga de artefactos ML a S3 y **teardown** completo post-hackathon.

---

## Estándares obligatorios

1. **Región Única `us-east-2`:**
   - Todos los scripts (`deploy.sh` / `deploy.ps1`, `teardown`) y `samconfig` deben fijar `--region us-east-2`.
   - En `template.yaml`, validar la región o usar referencias dinámicas `AWS::Region` consistentes con `us-east-2`.
2. **Recursos Requeridos en `infra/template.yaml`:**
   - **Amazon S3 Bucket:** para artefactos ML (`model.tar.gz`) y `backtest_report.json`. Bloqueo de acceso público habilitado (`PublicAccessBlockConfiguration` todo `true`), cifrado en reposo (`AES256`) y lifecycle policy si corresponde.
   - **Amazon SageMaker Serverless Inference:**
     - `AWS::SageMaker::Model` apuntando a la imagen oficial de Scikit-Learn en `us-east-2` y a `ModelDataUrl` en S3.
     - `AWS::SageMaker::EndpointConfig` con `ServerlessConfig`: **`MemorySizeInMB: 2048`** y **`MaxConcurrency: 5`**.
     - `AWS::SageMaker::Endpoint` conectado al `EndpointConfig`.
   - **Amazon DynamoDB Table:**
     - `BillingMode: PAY_PER_REQUEST` (Single-Table Design: `PK` String, `SK` String + GSI si se consulta historial cronológico global).
     - `PointInTimeRecoverySpecification` o cifrado SSE habilitado por defecto.
   - **AWS Lambda Functions (Python 3.11):**
     - Timeout explícito acorde al uso (ej. `29s` para endpoints con SageMaker cold start + Bedrock; `10s` para lectura de historial/backtest).
     - Variables de entorno inyectadas desde `Ref` / `GetAtt` (`SAGEMAKER_ENDPOINT_NAME`, `BEDROCK_MODEL_ID`, `DYNAMODB_TABLE_NAME`, `ARTIFACTS_BUCKET_NAME`, `BACKTEST_REPORT_KEY`, `CORS_ALLOWED_ORIGIN`).
   - **Amazon API Gateway HTTP API (`AWS::Serverless::HttpApi`):**
     - Configuración CORS estricta (`AllowOrigins`, `AllowMethods`, `AllowHeaders`).
3. **IAM de Mínimo Privilegio:**
   - Prohibido `Resource: "*"` en S3, DynamoDB, SageMaker o Bedrock cuando pueda acotarse al ARN del recurso.
   - Separar permisos por función (ej. las Lambdas de solo lectura no tienen `dynamodb:PutItem` ni `sagemaker:InvokeEndpoint`).
   - El `SageMakerExecutionRole` debe tener permisos acotados exclusivamente al bucket S3 de artefactos del proyecto y logs de CloudWatch correspondientes.
4. **Outputs Claros y Script de Teardown:**
   - `Outputs` obligatorios en `template.yaml`: `ApiBaseUrl`, `ArtifactsBucketName`, `SageMakerEndpointName`, `DynamoDbTableName`.
   - Proveer comando/script de **teardown** que vacíe el bucket S3 (o versione objetos si aplica) y ejecute `sam delete --stack-name ... --region us-east-2` para garantizar **$0 de costo residual** tras el hackathon (especialmente asegurando eliminación del Endpoint de SageMaker y recursos asociados).

---

## Patrones de diseño

- **Parametrización Limpia:** Parámetros SAM (`EnvironmentName`, `BedrockModelId`, `ModelDataS3Key`, `CorsAllowedOrigin`, `SklearnContainerImageUri`) sin valores sensibles hardcodeados.
- **Despliegue en Dos Fases si Aplica (Artifact-First):**
  1. Provisionar bucket S3 (o usar bucket dedicado de artefactos) y subir `model.tar.gz` + `backtest_report.json` antes de crear el `SageMaker::Model` para evitar fallos de CloudFormation por objeto inexistente.
  2. Ejecutar `sam build && sam deploy` verificando `sam validate --lint`.

---

## Checklist de verificación

- [ ] `sam validate --lint` pasa sin errores ni advertencias críticas.
- [ ] `EndpointConfig` de SageMaker usa `ServerlessConfig` con `MemorySizeInMB: 2048` y `MaxConcurrency: 5`.
- [ ] DynamoDB usa `BillingMode: PAY_PER_REQUEST`.
- [ ] Todas las políticas IAM están acotadas por ARN y cumplen mínimo privilegio.
- [ ] `Outputs` expone claramente la `ApiBaseUrl` y nombres de recursos creados.
- [ ] Existe procedimiento probado y documentado de **teardown** completo en `us-east-2`.
