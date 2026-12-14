# AGENTS.md — Constitución de Ingeniería de Hornada Justa (BakeOps AI)

> **Proyecto:** Hornada Justa (*BakeOps AI*) — Hackathon AWS desde Cero (Reto 1: Copilotos Inteligentes)  
> **Región AWS única:** `us-east-2` (US East - Ohio)  
> **Versión de gobierno:** Etapa 1 — Bootstrap Enterprise

---

## 1. Principio Arquitectónico Central

> **"El modelo predice (SageMaker), el dominio calcula (Newsvendor en Python puro), Bedrock explica y el humano decide."**

Esta separación de responsabilidades es **inviolable**:

1. **Predicción probabilística (`ml/` + Amazon SageMaker Serverless Inference):**
   - El modelo de Machine Learning estima exclusivamente la distribución de demanda futura mediante regresión por cuantiles (`P10` a `P90`).
   - El modelo **no** decide cuánto producir ni calcula márgenes o ahorros financieros.
2. **Cálculo económico determinista (`backend/src/domain/`):**
   - Toda cantidad óptima de producción ($q^*$), razón crítica ($c_u / (c_u + c_o)$), riesgo de quiebre de stock, merma esperada y ahorro financiero respecto al baseline se calcula exclusivamente en código Python puro y determinista, respaldado por pruebas unitarias.
   - **Prohibición absoluta:** Ningún LLM (Amazon Bedrock ni otro) puede inventar, estimar, redondear o recalcular números de negocio.
3. **Explicación ejecutiva y accionable (Amazon Bedrock Converse API):**
   - Bedrock recibe **únicamente** métricas y cantidades ya calculadas y validadas por el dominio, y genera narrativa estructurada en español profesional para el dueño de la panadería.
   - Toda salida de Bedrock debe pasar por validación estructural y de fidelidad numérica; ante cualquier falla, se activa un **fallback determinista**.
4. **Decisión humana (Frontend Next.js + Simulador What-If):**
   - El copiloto asiste y recomienda con total transparencia (incluyendo panel técnico colapsable para auditoría), pero la decisión operativa final corresponde siempre al panadero.

---

## 2. Stack Tecnológico Oficial

| Capa | Tecnología | Estándar / Restricción |
| :--- | :--- | :--- |
| **Región Cloud** | AWS `us-east-2` (Ohio) | Prohibido desplegar recursos fuera de `us-east-2`. |
| **Machine Learning** | Python 3.11, `scikit-learn` (`GradientBoostingRegressor`), `pandas`, `numpy` | Entrenamiento reproducible en CPU, sin *data leakage*, empaquetado `model.tar.gz`. |
| **Inferencia ML** | Amazon SageMaker Serverless Inference | Contenedor oficial Scikit-Learn, manejo explícito de *cold starts* y timeouts. |
| **Backend Serverless** | Python 3.11, AWS Lambda, API Gateway HTTP API, AWS SAM | Arquitectura Hexagonal (Ports & Adapters), Pydantic v2, type hints estrictos. |
| **Copiloto Generativo** | Amazon Bedrock (`Converse API` en `us-east-2`) | Configurable via `BEDROCK_MODEL_ID` (ej. GLM 4.7 Flash / DeepSeek V3.2), fallback obligatorio. |
| **Persistencia & Artefactos** | Amazon DynamoDB (`PAY_PER_REQUEST`, Single-Table), Amazon S3 | Acceso con IAM de mínimo privilegio (ARNs específicos). |
| **Frontend** | Next.js (App Router), TypeScript `strict`, Tailwind CSS, shadcn/ui, Recharts, Zod | Generación estática (`output: 'export'`) desplegada en AWS Amplify Hosting. |
| **Contratos** | OpenAPI 3.1 (`contracts/`) + Pydantic v2 + Zod | Fuente única de verdad entre backend y frontend. |

---

## 3. Mandatos de Ingeniería y Calidad

1. **SOLID y DRY:**
   - Responsabilidad única por módulo, clase y función.
   - Prohibido duplicar fórmulas económicas, esquemas de validación o clientes HTTP/AWS.
2. **Arquitectura Hexagonal (Ports & Adapters):**
   - `domain/` y `application/` deben ser completamente agnósticos a la nube y al transporte.
   - Prohibido importar `boto3`, `botocore`, `os.environ`, `requests`, `urllib` o SDKs HTTP dentro de `domain/` o `application/`.
   - La inyección de dependencias mediante puertos (`typing.Protocol` / `ABC`) se ensambla únicamente en `infrastructure/`.
3. **Tipado estricto y validación en bordes:**
   - **Python:** Type annotations completas (`mypy` / `ruff` limpios) + DTOs inmutables y validación con **Pydantic v2**.
   - **TypeScript:** `strict: true` (cero `any` implícito o explícito injustificado) + validación de respuestas HTTP en runtime con **Zod**.
4. **Seguridad y Cero Secretos:**
   - Prohibido hardcodear `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, tokens, ARNs privados de cuentas reales o archivos `.env`.
   - Roles IAM de mínimo privilegio por función Lambda, sin `Resource: "*"` cuando pueda acotarse al ARN del recurso.
   - Logging estructurado en JSON con `correlation_id` y **cero PII**.
5. **Convención Bilingüe Estricta:**
   - **Inglés técnico:** Todo el código fuente (clases, funciones, variables, tipos, rutas internas, docstrings técnicos), esquemas OpenAPI, infraestructura IaC y mensajes de commit.
   - **Español profesional:** Interfaz de usuario (UI), respuestas y narrativa del copiloto Bedrock, documentación orientada a producto/negocio y `README.md`.

---

## 4. Estructura del Monorepo

```text
hornada-justa-aws/
├── AGENTS.md                  # Constitución del proyecto (este archivo)
├── .agent/
│   ├── rules/                 # Reglas permanentes de ingeniería, seguridad y GitFlow
│   └── skills/                # 6 skills especializadas por dominio técnico
├── ml/                        # ETL, entrenamiento cuantílico, backtest y artefactos SageMaker
├── backend/                   # Backend Python 3.11 Hexagonal (AWS Lambda)
├── frontend/                  # Next.js App Router (output: 'export') + Amplify
├── infra/                     # AWS SAM (template.yaml) y scripts de deploy/teardown
├── contracts/                 # Contrato OpenAPI compartido
└── docs/                      # Arquitectura, diagramas y evidencias del hackathon
```

---

## 5. Gobierno Operativo: Reglas y Skills

Antes de implementar o modificar cualquier componente, los agentes deben respetar las reglas permanentes en `.agent/rules/` y activar la skill correspondiente en `.agent/skills/`:

- **Reglas obligatorias:**
  - `.agent/rules/01-solid-dry-clean-arch.md`
  - `.agent/rules/02-aws-serverless-security.md`
  - `.agent/rules/03-gitflow-conventional-commits.md`
- **Skills especializadas:**
  - `ml-newsvendor-sagemaker` — ETL sin *leakage*, cuantiles, backtest y empaquetado SageMaker.
  - `aws-serverless-backend` — Hexagonal Python 3.11, Newsvendor puro, puertos y adaptadores AWS.
  - `bedrock-copilot-prompts` — Bedrock Converse API, prompts JSON, guardrails numéricos y fallback.
  - `aws-iac-deploy` — AWS SAM `us-east-2`, IAM mínimo privilegio, outputs y teardown.
  - `nextjs-enterprise-ui` — Next.js static export, features, Zod, UI panadero + panel técnico.
  - `qa-security-release` — Auditoría de seguridad, tests, smoke tests, Mermaid y guion demo 4:25 min.
