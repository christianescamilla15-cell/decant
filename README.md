# Decant

[![ci](https://github.com/christianescamilla15-cell/decant/actions/workflows/ci.yml/badge.svg)](https://github.com/christianescamilla15-cell/decant/actions/workflows/ci.yml)
[![seguridad](https://github.com/christianescamilla15-cell/decant/actions/workflows/seguridad.yml/badge.svg)](https://github.com/christianescamilla15-cell/decant/actions/workflows/seguridad.yml)

**Español** · [English](README.en.md)

**Cómo se demuestra que un sistema nuevo hace lo mismo que el viejo.**

Decant reescribe un sistema de pagos internacionales de SQL Server en .NET 10 y PostgreSQL, y compara los dos dato por dato
hasta que cada diferencia es cero o tiene explicación. Que las pruebas pasen no basta: las escribió la misma gente que pudo
entender mal la regla.

El banco es inventado y sus tres años de operaciones también, con errores sembrados a propósito. El método viene de
modernizaciones reales en las que trabajé.

## Qué se comparó y qué salió

| Pregunta | Cómo se contesta | Resultado |
|---|---|---|
| ¿Se copiaron bien los datos? | Las 7 tablas, byte por byte, después de [las correcciones documentadas](docs/parches.md) | 13.7 millones de celdas: ninguna falta, sobra ni cambia |
| ¿El programa nuevo sabe calcular? | Recibe lo que se capturó, nunca lo que calculó el viejo | Las 11 reglas coinciden al 100 % |
| ¿Los reportes dicen lo mismo? | Renglón por renglón, contra lo último que publicó el viejo | 0 defectos nuestros. Lo distinto son 181 pagos confirmados después y la zona horaria, que el viejo no escribe |
| ¿La comparación sabe reprobar? | Seis reportes echados a perder a propósito | Los seis reprueban |

Un comando repite la comparación y escribe [el informe](paridad/informe/paridad.md).

## Lo que salió mal, y sirvió

- **Leer el código viejo con un programa no alcanzó.** En tres rondas se sembraron 9 errores que el autor del analizador no
  conocía, y no vio ninguno ([la última ronda](radiografia/CONTROL_CIEGO_3.md)). Comparar lo que cada programa deja
  escrito y lo que cada consulta devuelve sí detectó los 6 que tienen efecto ([paso 6 del plan](docs/s3/PLAN.md)). Por
  eso manda la comparación.
- **La comparación encontró un error del sistema nuevo:** 5 folios en otro orden, en la hora que se repite cuando termina
  el horario de verano. Ya tiene su regla y su prueba.
- **Un error del viejo se copió a propósito.** Calcula la hora de liquidación sin contar el horario de verano. Corregirlo
  sin avisar movería 41,414 horas que alguien ya dio por buenas, así que se replica, se mide y queda como pregunta para
  negocio ([ADR 0006](docs/adr/0006-defectos-del-legado-se-replican-hasta-decidir.md)).

## Hasta dónde llega

| | |
|---|---|
| Hecho | El sistema viejo que corre, el análisis de su código, el sistema nuevo y la comparación |
| Hecho, del ensayo del cambio | Medir el corte por dos caminos, cargar mes por mes con vuelta atrás y aplicar lo capturado ese mismo día |
| Falta | Que los dos convivan, el guion completo del cambio en el CI y retirar lo que ya nadie usa ([plan](docs/s3/PLAN.md)) |

La API no pide credenciales: es una demo local ([ADR 0012](docs/adr/0012-api-sin-autenticacion-en-el-alcance-de-la-demo.md)).

## Con tus datos

`paridad/` conoce las tablas de este banco. [`cotejo/`](cotejo) no conoce ninguna: recibe lo que exporta cada sistema en CSV
y un archivo que dice cómo se lee.

```
python -m cotejo cotejo/ejemplo/viejo.csv cotejo/ejemplo/nuevo.csv cotejo/ejemplo/reglas.toml
```

En el ejemplo encuentra un pago con el día y el mes al revés, y uno que sólo está en el nuevo. Sólo dice «cuadra» si:

- cada diferencia es cero, o está en el archivo con su motivo y quién la aceptó;
- se compararon todas las columnas, o dice por qué alguna no;
- se prueba a sí mismo: altera un renglón, columna por columna, y comprueba que lo nota. Así aparece la explicación tan
  amplia que taparía un error nuevo.

Usa sólo Python 3.12. Con un millón de renglones y seis columnas encontró un centavo distinto en 39 segundos, con 525 MB de
memoria, en una laptop. No se conecta a ninguna base ni compara un renglón contra varios.

## Qué hay en cada carpeta

| | |
|---|---|
| [`legado/`](legado) | El sistema viejo: SQL Server en Docker, tres años de datos que salen siempre iguales, su pantalla y su proceso nocturno. También [el catálogo de errores sembrados](legado/TRAMPAS.md) |
| [`radiografia/`](radiografia) | El programa que lee el código viejo y busca lo que puede dar sorpresas |
| [`universo/`](universo) | Lo que se capturó, separado de lo que el viejo calculó |
| [`src/`](src) y [`tests/`](tests) | El sistema nuevo, por capas, y sus pruebas |
| [`paridad/`](paridad) | La comparación y su informe |
| [`corte/`](corte) | El ensayo del día del cambio |
| [`cotejo/`](cotejo) | La misma idea para tus datos: compara dos exportaciones cualesquiera |
| [`docs/`](docs) | Arquitectura, [reglas con su prueba](docs/reglas.md) y decisiones |

## Cómo ejecutar

Requiere Docker, Python 3.12 y, para el TO-BE, el SDK de .NET 10.

```
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
export DECANT_SA_PASSWORD='Una-Clave-Larga-1'   # contraseña de sa del contenedor local
./ciclo.sh                                       # lo mismo que corre el CI, con tiempos por paso
pytest -m integracion                            # contra el legado que dejó arriba ciclo.sh
docker compose -f legado/docker-compose.yml down -v
```

TO-BE y paridad (requieren .NET 10 SDK y el legado que dejó `./ciclo.sh` arriba):

```
dotnet build Decant.slnx -c Release
dotnet test Decant.slnx                          # dominio, aplicación, arquitectura, infraestructura y API
export DECANT_PG_PASSWORD='otra-clave' DECANT_PG_PUERTO=15450
docker run -d --name decant-pg -e POSTGRES_USER=decant -e POSTGRES_PASSWORD="$DECANT_PG_PASSWORD" \
  -p 127.0.0.1:15450:5432 postgres:16-alpine
python -m paridad --manifiesto respaldos/respaldo_2023-12-29.json   # → paridad/informe/paridad.md
pytest -m paridad                                # T4 y las demás pruebas sobre el informe
dotnet src/Decant.Cli/bin/Release/net10.0/decant.dll configuracion   # banderas y destinos por ambiente
docker rm -f -v decant-pg                        # -v: también el volumen de datos (≈ 2.7 GB)
```

Paso a paso del legado:

```
docker compose -f legado/docker-compose.yml up -d --wait
python -m legado esquema --recrear
python -m legado cargar                     # 3 años, semilla fija → la misma huella siempre
python -m legado pantalla &                 # http://127.0.0.1:8080/
python -m legado respaldar                  # respaldos/bfn_divisas_2023-12-29.bak + msdb + manifiesto
python -m legado.vivo                       # delta del mismo día, escrituras tras el congelamiento y choques de S3
python -m legado.extraer_pantalla --fecha 2023-12-29 --salida legado/datos/delta_por_pantalla.jsonl
python -m radiografia --manifiesto respaldos/respaldo_2023-12-29.json
python -m radiografia.veredictos --manifiesto respaldos/respaldo_2023-12-29.json
python -m radiografia.medicion --trampas legado/TRAMPAS.md \
    --trampas legado/TRAMPAS_CIEGAS.md --conocido legado/TRAMPAS_CIEGAS.md \
    --trampas legado/TRAMPAS_CIEGAS_2.md --conocido legado/TRAMPAS_CIEGAS_2.md   # % por catálogo, con veredictos
```

## Más detalle

- [Resultados completos](docs/resultados.md): qué se midió, cómo y con qué controles.
- [Pruebas](docs/resultados.md#pruebas): 181 sin base, 16 contra SQL Server, 262 de .NET y 8 sobre el informe.
- [Arquitectura](docs/arquitectura/README.md) y [decisiones](docs/adr).

## Seguridad

Ver [SECURITY.md](SECURITY.md). CodeQL, Semgrep (bloqueante), Trivy, gitleaks, SBOM y una revisión de
confidencialidad corren en cada cambio (`.github/workflows/seguridad.yml`). Todo dato es inventado: el banco, sus
clientes, sus corresponsales (BIC `FICT…`) y sus CLABE (banco `987`). Sólo los estándares son reales: ISO 4217,
ISO 20022 `pacs.008`, MT103 y el dígito de control de la CLABE.

## Licencia

[MIT](LICENSE).
