# Hornada Justa (BakeOps AI)

![AWS Region](https://img.shields.io/badge/AWS%20Region-us--east--2%20(Ohio)-FF9900?style=flat-square&logo=amazonaws)
![Python](https://img.shields.io/badge/Python-3.11-3776AB?style=flat-square&logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-15%20(Standalone%20%2F%20OpenNext)-000000?style=flat-square&logo=nextdotjs)
![TypeScript](https://img.shields.io/badge/TypeScript-Strict-3178C6?style=flat-square&logo=typescript&logoColor=white)
![Tests](https://img.shields.io/badge/Tests-20%2F20%20Passing-2EA44F?style=flat-square)
![Hackathon](https://img.shields.io/badge/Hackathon-AWS%20desde%20Cero%20(Reto%201)-232F3E?style=flat-square)

**Copiloto inteligente de planificación diaria de producción para panaderías artesanales**, construido sobre arquitectura 100 % *serverless* en AWS (`us-east-2`) para el **Hackathon AWS desde Cero — Reto 1: Copilotos Inteligentes**.

---

## Enlaces en Vivo (Prueba en 1 Clic)

- **Aplicación Web Pública (AWS Amplify Gen 3):** [https://hornada-justa-aws.amplify.app](https://hornada-justa-aws.amplify.app)
- **Health Check API (API Gateway HTTP API v2 · `us-east-2`):** [https://rv5ivin742.execute-api.us-east-2.amazonaws.com/health](https://rv5ivin742.execute-api.us-east-2.amazonaws.com/health)
- **Contrato OpenAPI 3.1 (Fuente Única de Verdad):** [`contracts/openapi.yaml`](contracts/openapi.yaml)
- **Repositorio GitHub:** [https://github.com/franco-cristian/hornada-justa-aws](https://github.com/franco-cristian/hornada-justa-aws)

---

## El Problema y Nuestra Diferenciación

> **Por qué Hornada Justa no es "otro pronóstico de ventas".**

Una panadería artesanal enfrenta cada madrugada una decisión con **costos asimétricos**:
- Si hornea **de menos**, pierde el margen de cada venta perdida (*underage cost*, $c_u = p - c$).
- Si hornea **de más**, pierde el costo neto de cada unidad perecedera que sobra al cierre (*overage cost*, $c_o = c - s$, descontando cualquier valor de recupero $s$).

Predecir el promedio de ventas (`P50`) ignora esa asimetría económica. **Hornada Justa** resuelve el problema mediante el modelo clásico de **Newsvendor sobre distribución probabilística por cuantiles**, gobernado por una regla arquitectónica inviolable:

> **"El modelo predice (SageMaker), el código calcula (Dominio Python), Bedrock explica y el humano decide."**

$$q^* = \frac{c_u}{c_u + c_o} = \frac{p - c}{p - s}$$

1. **SageMaker predice (`P10`–`P90`):** Un ensamble de 9 modelos cuantílicos (`GradientBoostingRegressor`) estima la distribución completa de demanda futura sin decidir cuánto hornear.
2. **Dominio Python calcula (`NewsvendorOptimizer`):** Interpola linealmente el cuantil crítico $q^*$ (o la política conservadora `Guardián de Merma` con tope $q \le 0{,}65$) en Python puro determinista. **Ningún LLM inventa, estima ni recalcula cifras financieras.**
3. **Amazon Bedrock explica (`Converse API`):** Recibe exclusivamente las métricas verificadas por el dominio y redacta un plan accionable en español neutro con formato JSON estricto, validado por un guardrail de fidelidad numérica post-respuesta y respaldado por *Circuit Breaker* + *fallback* determinista.
4. **El panadero decide:** Ajusta precios o estrategias en el **Simulador What-If** en tiempo real (`EUR`, `USD`, `ARS`, `MXN`, `BRL`, `COP`), exporta su orden en `.md`/`.json` y cierra la jornada registrando las ventas reales en DynamoDB.

---

## Resultados Reales Verificados (Backtest Out-of-Sample de 56 Días)

Evaluación *walk-forward* estrictamente cronológica (sin *data leakage*) sobre los últimos **56 días abiertos** (`2022-08-04` al `2022-09-30`) del dataset real *French Bakery Daily Sales*, comparando **Hornada Justa** frente al **Baseline Naive** (repetir la venta del mismo día de la semana anterior, `lag_7`), con razón costo/precio estándar (`0.40`, $q^* = 0{,}60$):

| Producto (Top 5) | Precio (€) | $q^*$ | Ganancia Base (€) | Ganancia Hornada Justa (€) | Incremental (€) | Incremental (%) | Merma Base (uds) | Merma HJ (uds) | Reducción Merma (%) | Servicio Base → HJ |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `TRADITIONAL BAGUETTE` | 1,20 € | 0,60 | 9.123,84 € | 10.090,32 € | **+966,48 €** | +10,59 % | 2.859 | 1.159 | **-59,46 %** | 55,4 % → 64,3 % |
| `FORMULE SANDWICH` | 6,50 € | 0,60 | 1.131,00 € | 1.251,90 € | **+120,90 €** | +10,69 % | 147 | 147 | 0,00 % | 62,5 % → 71,4 % |
| `CROISSANT` | 1,10 € | 0,60 | 1.802,90 € | 2.127,84 € | **+324,94 €** | +18,02 % | 968 | 768 | **-20,66 %** | 53,6 % → 73,2 % |
| `PAIN AU CHOCOLAT` | 1,20 € | 0,60 | 1.682,40 € | 1.820,88 € | **+138,48 €** | +8,23 % | 761 | 618 | **-18,79 %** | 64,3 % → 67,9 % |
| `BANETTE` | 1,05 € | 0,60 | 1.286,88 € | 1.269,45 € | -17,43 € | -1,35 % | 455 | 579 | +27,25 % | 71,4 % → 66,1 % |
| **TOTAL TOP 5** | — | — | **15.027,02 €** | **16.560,39 €** | **+1.533,37 €** | **+10,20 %** | **5.190** | **3.271** | **-36,97 %** | **61,4 % → 68,6 %** |

- **Ganancia incremental neta verificada:** `+1.533,37 €` (`+10,20 %` en 56 días de apertura).
- **Reducción neta de merma:** `-1.919 unidades` (`-36,97 %` menos pan desperdiciado).
- **Nivel de servicio promedio:** `68,6 %` frente a `61,4 %` de la regla tradicional (`Pinball Loss` promedio: `7,2784` · `MAE P50`: `17,81 uds`).

---

## Arquitectura AWS (`us-east-2`)

```mermaid
flowchart TB
    subgraph Client["Cliente & Presentación"]
        Browser["Navegador Web (Panadero / Jurado)"]
        Amplify["AWS Amplify Gen 3 (Next.js 15 + OpenNext Standalone + Zod)"]
    end

    subgraph EdgeCompute["Edge & Cómputo Serverless (us-east-2)"]
        APIGW["Amazon API Gateway HTTP API v2 (Throttling 5 RPS / 10 Burst + CORS)"]
        Lambda["AWS Lambda Python 3.11 (Arquitectura Hexagonal + RFC 7807)"]
    end

    subgraph Intelligence["Capa de Inteligencia AWS (us-east-2)"]
        SageMaker["Amazon SageMaker Serverless (hornada-justa-quantile-endpoint · Zero-Pickle NumPy P10-P90)"]
        Bedrock["Amazon Bedrock Converse API (zai.glm-4.7-flash + Fallback deepseek.v3.2 + Circuit Breaker)"]
    end

    subgraph DataObs["Persistencia, Artefactos & Observabilidad"]
        DynamoDB["Amazon DynamoDB (HornadaJustaDecisions · Single-Table + GSI1/GSI2 + PITR)"]
        S3["Amazon S3 Privado AES256 (/reports/* + models/quantile-gbdt/model.tar.gz)"]
        CW["Amazon CloudWatch Logs (JSON estructurado + correlation_id, sin PII)"]
    end

    Browser -->|HTTPS| Amplify
    Browser -->|REST JSON + Zod| APIGW
    APIGW -->|AWS_PROXY 2.0| Lambda
    Lambda -->|InvokeEndpoint| SageMaker
    Lambda -->|Converse + Guardrail| Bedrock
    Lambda -->|PutItem / Query / Conditional UpdateItem| DynamoDB
    Lambda -->|GetObject /reports/* con caché TTL| S3
    SageMaker -->|Carga model.tar.gz| S3
    Lambda -->|Logs JSON| CW
```

### Flujo de Decisión vs. Simulador What-If

```mermaid
sequenceDiagram
    autonumber
    participant UI as Next.js (Amplify)
    participant API as API Gateway + Lambda
    participant SM as SageMaker Serverless
    participant DOM as Dominio Python (Newsvendor)
    participant BR as Bedrock Converse
    participant DDB as DynamoDB

    Note over UI,DDB: Flujo 1 — Decisión Completa (POST /api/v1/decisions)
    UI->>API: product_article, target_date, precios EUR, display_currency
    API->>SM: Feature vector (16 variables sin leakage)
    SM-->>API: Cuantiles P10..P90 + Top Drivers (~2.6 ms caliente)
    API->>DOM: NewsvendorOptimizer.optimize(p, c, s, estrategia)
    DOM-->>API: recommended_quantity, q*, stockout_pct, profit_p50
    API->>BR: Converse(cifras verificadas en moneda visualizada)
    alt Respuesta válida y fiel al número óptimo
        BR-->>API: JSON estructurado en español neutro
    else Timeout, error API o violación de NumericalFidelityValidator
        API->>DOM: DeterministicCopilotNarrator (Circuit Breaker + Fallback)
    end
    API->>DDB: PutItem Single-Table (PK/SK + GSI1 + GSI2)
    API-->>UI: 200 OK + Decisión + Narrativa + Telemetría

    Note over UI,DDB: Flujo 2 — Simulador What-If Instantáneo (POST /api/v1/simulate)
    UI->>API: Nuevos precios/estrategia + cuantiles ya predichos
    API->>DOM: Recalcula q*, Q* y curva P10..P90 (0 llamadas a SageMaker/Bedrock)
    API-->>UI: 200 OK (< 30 ms) + Curva de sensibilidad
```

---

## Servicios de AWS Utilizados

| Servicio AWS (`us-east-2`) | Rol en la Arquitectura | Por qué se eligió | Problema que resuelve |
| :--- | :--- | :--- | :--- |
| **AWS Amplify Hosting (Gen 3)** | Hosting y CI/CD del frontend Next.js 15 | Integración nativa con monorepo (`amplify.yml`) y adaptador OpenNext | Publicación HTTPS reproducible sin administrar servidores web |
| **Amazon API Gateway (HTTP API v2)** | Puerta de entrada REST con CORS y throttling | Menor latencia y costo (~70 % menos que REST API v1) con rate limiting integrado | Protege el backend contra picos abusivos (*Denial-of-Wallet*: `5 RPS / 10 Burst`) |
| **AWS Lambda (Python 3.11)** | Orquestador Hexagonal de casos de uso y dominio | Cómputo *pay-per-use* sin estado con arranque rápido | Ejecuta la matemática Newsvendor determinista y los guardrails de IA |
| **Amazon SageMaker Serverless Inference** | Inferencia de cuantiles (`MemorySizeInMB: 2048`, `MaxConcurrency: 5`) | Escala a cero sin instancias EC2 encendidas 24/7 | Desacopla el modelo ML del backend y entrega `P10–P90` en ~2.6 ms en caliente |
| **Amazon Bedrock (`Converse API`)** | Generación de narrativa ejecutiva (`zai.glm-4.7-flash` / `deepseek.v3.2`) | API unificada y sin gestión de infraestructura GPU | Traduce métricas técnicas a acciones claras para el panadero sin inventar cifras |
| **Amazon DynamoDB** | Persistencia Single-Table (`PAY_PER_REQUEST`, PITR + SSE) | Latencia de milisegundos de un dígito y costo cero en reposo | Guarda el historial auditable y el cierre atómico de ventas reales (`GSI1`/`GSI2`) |
| **Amazon S3** | Repositorio cifrado AES256 de `model.tar.gz`, reportes y artefactos | Almacenamiento duradero privado con bloqueo público total | Sirve `product_catalog.json`, `backtest_report.json` y el paquete de SageMaker |
| **AWS CloudFormation + IAM + CloudWatch** | IaC declarativa, roles acotados por ARN y logs JSON | Trazabilidad completa y *teardown* limpio en un comando | Garantiza mínimo privilegio, observabilidad con `correlation_id` y $0 residual |

---

## Arquitectura Enterprise, Patrones de Diseño y Seguridad

- **Arquitectura Hexagonal (Ports & Adapters):** `backend/src/domain/` y `backend/src/application/` tienen **0 imports** de `boto3`, `botocore` u `os.environ`. Toda integración AWS se inyecta mediante protocolos segregados (`QuantileInferencePort`, `CopilotNarratorPort`, `DecisionRepositoryPort`, `ArtifactCatalogPort`).
- **Patrones Aplicados:** *Strategy Pattern* (`NewsvendorOptimalStrategy` vs. `WasteGuardStrategy`), *Repository Pattern* (Single-Table DynamoDB), *Composition Root* (`Container`), *Circuit Breaker* (apertura por 60s tras 3 fallos consecutivos en Bedrock) + *Graceful Fallback* determinista.
- **Guardrail de Fidelidad Numérica (`NumericalFidelityValidator`):** Valida el esquema JSON de Bedrock con Pydantic v2, verifica que aparezca la cantidad exacta recomendada, bloquea directivas contradictorias (`"reduce la producción en X"` o `"reducir la merma en -X"`) y exige coherencia con `REDUCE_MERMA` vs. `AUMENTA_COBERTURA`.
- **Zero-Pickle Security (`allow_pickle=False`):** Los 9 árboles `GradientBoostingRegressor` se exportan a arreglos NumPy primitivos (`model_bundle.npz` + `metadata.json`), eliminando deserialización `pickle`/`joblib` y dependencias de versión entre entrenamiento y SageMaker.
- **Hardening HTTP & AWS:**
  - Errores uniformes **RFC 7807** (`application/problem+json`) con `correlation_id`, sanitizando errores `503` internos (sin exponer nombres de endpoints ni excepciones `ClientError`).
  - Cabeceras `X-Content-Type-Options: nosniff` y `Cache-Control: no-store`.
  - Lista blanca estricta en `display_currency` (`EUR`, `USD`, `ARS`, `MXN`, `BRL`, `COP`) y cotas numéricas máximas contra *prompt injection* y payloads anómalos.
  - Cierre de jornada atómico en DynamoDB (`ConditionExpression`) devolviendo **HTTP `409 Conflict`** si la decisión ya fue cerrada.
  - IAM de mínimo privilegio: Lambda limitada a `/reports/*` en S3, ARN exacto del endpoint SageMaker, modelos Bedrock explícitos y tabla/índices DynamoDB; ECR separado con `ecr:GetAuthorizationToken` y repositorio oficial acotado.

---

## Rigor Científico y Trade-offs de Ingeniería

1. **Limpieza semántica del dominio panadero:** Se excluye `COUPE` (`0,15 €`, servicio de rebanado) y artículos misceláneos (`EXCLUDED_ARTICLES`, `unit_price >= 0.50 €`) para optimizar únicamente piezas horneadas reales.
2. **Calendario real sin ceros ficticios:** Los rezagos (`lag_1`, `lag_7`, `lag_14`) y ventanas móviles (`shift(1)`) se reindexan exclusivamente sobre días con tickets registrados en el CSV; los días de cierre de la panadería nunca se imputan como demanda `0`.
3. **Coherencia temporal (`2022-10-01`):** El dataset cierra el `30/09/2022`, por lo que el copiloto sugiere por defecto el `01/10/2022` para que `lag_7` y los rezagos recientes correspondan al mismo ciclo semanal real.
4. **Limitación explícita de Demanda Censurada:** El dataset registra *ventas observadas* y no demanda latente cuando ocurre un quiebre de stock. En jornadas de agotamiento temprano, la venta realizada subestima la demanda real; tanto la UI como `backtest_report.json` documentan esta restricción.
5. **Trade-off Multi-Tenant Futuro:** Para el volumen del hackathon, `GSI1PK = "ALL_DECISIONS"` permite listar las últimas 20 decisiones en $O(1)$. En una evolución multi-sucursal, `GSI1PK` se particionaría como `TENANT#<bakery_id>#YYYY-MM` para evitar particiones calientes.

---

## Estructura del Monorepo y GitFlow

```text
hornada-justa-aws/
├── AGENTS.md                        # Constitución arquitectónica del proyecto
├── amplify.yml                      # Build AWS Amplify Gen 3 (appRoot: frontend)
├── .agent/
│   ├── rules/                       # Reglas permanentes (SOLID/Hexagonal, Seguridad AWS, GitFlow)
│   └── skills/                      # 6 skills especializadas de Antigravity
├── contracts/
│   └── openapi.yaml                 # Contrato OpenAPI 3.1 compartido
├── ml/
│   ├── requirements.txt
│   ├── src/                         # config, etl, features, newsvendor, model, backtest, train_pipeline
│   ├── sagemaker/                   # inference.py (zero-pickle) y deploy_endpoint.py
│   └── tests/                       # Pruebas de ETL, no-leakage, Newsvendor y paridad sklearn/NumPy
├── backend/
│   ├── requirements.txt             # Solo pydantic>=2.7,<3.0 (boto3 provisto por Lambda)
│   ├── requirements-dev.txt
│   ├── src/
│   │   ├── domain/                  # Entidades, excepciones, estrategias, NewsvendorOptimizer, features
│   │   ├── application/             # Puertos, schemas Pydantic v2, guardrails, casos de uso
│   │   ├── infrastructure/          # Adaptadores SageMaker, Bedrock, DynamoDB, S3, logging, DI Container
│   │   └── interfaces/http/         # Handler API Gateway HTTP API v2 + RFC 7807
│   └── tests/                       # Pruebas de dominio, casos de uso, guardrails y handler HTTP
├── frontend/
│   ├── next.config.ts               # output: "standalone" + images.unoptimized
│   ├── src/app/                     # layout.tsx, page.tsx, icon.svg, globals.css
│   ├── src/context/                 # CurrencyContext (EUR canónico + FX en vivo con fallback)
│   ├── src/lib/                     # api/client.ts, api/schemas.ts (Zod), currency.ts, formatters.ts
│   ├── src/components/              # Header, BakeOpsWorkspace, UI primitives accesibles
│   └── src/features/                # decision-copilot, what-if-simulator, backtest-analytics, decision-history
├── infra/
│   ├── template.yaml                # CloudFormation: DynamoDB, IAM mínimo privilegio, Lambda, HTTP API
│   └── deploy_backend.py            # Empaquetado Linux x86_64 + deploy + 5 smoke tests + --teardown
└── docs/
    └── aws-architecture-icons-guide.md
```

**Flujo GitFlow:** `main` (release estable) ← `release/v1.0.0` (QA & hardening) ← `develop` ← `feature/01..04-*` con *Conventional Commits* en inglés técnico.

---

## Guía de Reproducción Local, Despliegue IaC y Teardown ($0 Residual)

### 1. Dataset Público (Sin Datos Privados en Git)

Descarga el dataset público **French Bakery Daily Sales** desde Kaggle ([matthieugimbert/french-bakery-daily-sales](https://www.kaggle.com/datasets/matthieugimbert/french-bakery-daily-sales)) y guárdalo localmente en `ml/data/raw/bakery_sales.csv` (los `.csv` y artefactos `.tar.gz` están excluidos en `.gitignore`).

### 2. Entrenamiento ML y Suite Completa de Pruebas

```powershell
# 1. Crear entorno virtual e instalar dependencias ML + Backend Dev
py -3.12 -m venv .venv
.\.venv\Scripts\pip.exe install -r ml\requirements.txt -r backend\requirements-dev.txt

# 2. Calidad estática y tests Python (20/20 tests)
.\.venv\Scripts\ruff.exe check backend ml infra
.\.venv\Scripts\mypy.exe backend\src
.\.venv\Scripts\python.exe -m pytest ml\tests backend\tests -v

# 3. Entrenar cuantiles, verificar paridad NumPy vs sklearn, correr backtest y empaquetar model.tar.gz
.\.venv\Scripts\python.exe -m ml.src.train_pipeline

# 4. Verificación Frontend (Next.js + TypeScript strict)
cd frontend
npm ci
npm run typecheck
npm run lint
npm run build
```

### 3. Despliegue Reproducible en AWS (`us-east-2`)

```powershell
# 1. Subir model.tar.gz + reportes a S3 y desplegar SageMaker Serverless (2048 MB, MaxConcurrency 5)
.\.venv\Scripts\python.exe -m ml.sagemaker.deploy_endpoint

# 2. Empaquetar Lambda Python 3.11 (wheels manylinux2014_x86_64), desplegar CloudFormation y correr 5 smoke tests
.\.venv\Scripts\python.exe infra\deploy_backend.py --cors-origin https://hornada-justa-aws.amplify.app
```

### 4. Teardown Completo Post-Evaluación ($0 Costo Residual)

```powershell
# 1. Eliminar stack CloudFormation (API Gateway, Lambda, IAM Role, DynamoDB Table)
.\.venv\Scripts\python.exe infra\deploy_backend.py --teardown

# 2. Eliminar Endpoint Serverless, EndpointConfigs, Models de SageMaker y vaciar/borrar bucket S3
.\.venv\Scripts\python.exe -m ml.sagemaker.deploy_endpoint --teardown --delete-bucket
```
