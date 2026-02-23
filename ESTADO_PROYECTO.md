# Canvas Simulator — Estado y Visión

## Estado Actual

### Qué es
Simulador de la API de Canvas LMS que reproduce datos históricos de clickstream estudiantil (page views, enrollments, notas) del semestre 2023-S1. Permite al backend TM3 desarrollar sin depender de una instancia real de Canvas.

### Stack
Python 3.11, FastAPI, DuckDB (queries sobre archivos parquet en memoria), uvicorn. Dashboard con Alpine.js + Tailwind.

### Cómo funciona hoy
- Los datos provienen de `Plataforma-Educativa/DATA` y se filtran al semestre 2023-S1 con `scripts/prepare_data.py`
- Un **TimeMachine** mapea fechas históricas (2023) al presente, haciendo que los datos aparezcan gradualmente
- El TimeMachine **inicia pausado** — requiere que alguien haga click en "Start" en el dashboard
- Todo el estado (progreso de simulación, estadísticas, snapshots) vive en memoria
- Endpoints Canvas-compatibles: page_views, enrollments, courses, analytics

### Problemas
- **Estado en memoria**: si el servidor se reinicia o duerme, se pierde el progreso de la simulación. Hay que volver a hacer click en Start
- **No funciona en plataformas serverless/sleep**: Fly.io (`min_machines=0`) y Render duermen la instancia entre requests. Al despertar, el TimeMachine se resetea
- **Seguridad mínima**: token por defecto es `"dev-token"`, dashboard sin auth, datos con PII real (emails, notas, IPs de estudiantes)
- **Ingesta manual**: los datos se copian manualmente al servidor via SFTP

### Qué funciona bien
- API 100% compatible con Canvas — el backend TM3 no distingue del real
- DuckDB es rápido, archivos parquet por estudiante evitan full table scans
- Dashboard muestra el estado completo de la simulación en tiempo real
- Tests cubren los endpoints y la lógica temporal

---

## Cómo Debería Ser

### TimeMachine Stateless
El cambio central: `historical_now()` pasa de ser un estado mutable (start/pause/reset) a un **cálculo puro**:

```
historical_now = HISTORICAL_START + (ahora - SIMULATION_START)
```

No hay estado que perder. El servidor puede dormir, reiniciarse, cold-start — el reloj del sistema es la única fuente de verdad. Cada minuto real = un minuto más de datos visibles del semestre.

### Flujo con el Backend TM3
El backend TM3 hace polling cada hora. Cada request:
1. Cursos y enrollments → siempre retorna todo (no dependen del tiempo)
2. Page views y analytics → filtrados por `historical_now` — cada hora aparece 1 hora más de datos históricos
3. El simulador responde con la fecha real, la fecha histórica equivalente, y cuándo fue el último request del backend

### Request Tracking
El dashboard y `/health` muestran:
- Último request del backend (cuándo fue la última vez que TM3 pidió datos)
- Fecha real actual vs fecha histórica equivalente
- Días transcurridos de simulación
- Progreso del semestre (%)

### Debug Mode
Variable de entorno `DEBUG_MODE=true` habilita:
- Endpoint `/dashboard/set-time` para saltar a cualquier punto del semestre
- Controles de salto temporal en el dashboard
- En producción (`DEBUG_MODE=false`) estos no existen

### Seguridad (pendiente)
- Tokens fuertes obligatorios (no más `"dev-token"` por defecto)
- Dashboard protegido por token
- Anonimización de PII: hashear emails, enmascarar IPs antes de servir
- HTTPS forzado en deploy

### Datos (pendiente)
- Definir cómo ingestar nuevos datos (nueva carpeta de datos por definir)
- Evaluar: bundlear en Docker image vs storage externo vs volumen persistente
- Por ahora: local only, datos en `./data/`

---

## Resumen de la Transición

| Aspecto | Hoy | Futuro |
|---------|-----|--------|
| TimeMachine | Stateful (start/pause/reset) | Stateless (cálculo puro) |
| Reinicio servidor | Pierde progreso | Sin impacto |
| Dashboard | Controles de playback | Solo visualización + tracking |
| Primer request | Requiere click manual | Datos disponibles inmediatamente |
| Debug | Siempre habilitado | Gated por `DEBUG_MODE` |
| Auth | `"dev-token"` | Token fuerte obligatorio |
| PII | Expuesta | Anonimizada |
| Datos | SFTP manual | Por definir |
