# Práctica B

Entrenador web, abierto y optimizado para móviles, basado en el cuestionario
de examen teórico de conducción Categoría B de la Ciudad de Buenos Aires
(edición 2019).

## Funcionalidades

- Práctica ilimitada con respuesta inmediata.
- Repetición de errores después de 10 a 20 preguntas.
- Preguntas favoritas con un modo de práctica separado.
- Práctica de todos los temas por separado.
- Mapa de progreso por temas.
- Uso sin cuenta con progreso guardado en el dispositivo.
- Cuenta opcional con usuario y contraseña para sincronizar el progreso.
- Interfaz en español pensada para teléfonos.

## Ejecutar con Docker

```bash
cp .env.example .env
docker compose up --build
```

El sitio quedará disponible en `http://localhost:8000`.

La base SQLite se guarda en el volumen `practica-data`.

## Railway con Postgres

En Railway, conectá el servicio web al Postgres compartido con:

```text
DATABASE_URL=${{Postgres.DATABASE_URL}}
DATABASE_SCHEMA=practica_b
APP_SECRET=<cadena-aleatoria-larga>
SESSION_DAYS=30
PORT=8000
```

Las tablas se crean automáticamente dentro del esquema propio `practica_b`,
sin mezclarse con las de otros servicios. El volumen `/data` solo es necesario
cuando se usa SQLite; con Postgres el servicio web no requiere volumen.

## Desarrollo local

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
flask --app wsgi:app run --debug
```

## Datos y alcance

Las preguntas se conservan en español tal como aparecen en el documento de
origen. La clasificación temática es propia de este proyecto y se almacena por
separado.

Este proyecto no está afiliado al Gobierno de la Ciudad de Buenos Aires. El
cuestionario utilizado corresponde a 2019 y puede no reflejar cambios
normativos posteriores. El código se publica bajo la licencia MIT; esa licencia
no pretende otorgar derechos sobre el cuestionario ni sus imágenes de origen.
