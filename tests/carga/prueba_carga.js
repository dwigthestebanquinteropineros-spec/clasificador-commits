// Prueba de carga para el motor eco. Ejecutar con:
//   k6 run -e BASE_URL=http://localhost:8000 tests/carga/prueba_carga.js
import http from 'k6/http';
import { check, sleep } from 'k6';

export const options = {
  stages: [
    { duration: '20s', target: 10 },
    { duration: '40s', target: 25 },
    { duration: '20s', target: 0 },
  ],
  thresholds: {
    http_req_failed: ['rate<0.01'],
    http_req_duration: ['p(95)<200'],
  },
};

const BASE = __ENV.BASE_URL || 'http://localhost:8000';

const MENSAJES = [
  'feat(api): agrega endpoint de estadísticas',
  'fix: corrige error al conectar con la base de datos',
  'docs: actualiza el README',
  'refactor: simplifica el parser de configuración',
  'Optimiza la consulta de listados',
];

export default function () {
  const mensaje = MENSAJES[Math.floor(Math.random() * MENSAJES.length)];
  const respuesta = http.post(
    `${BASE}/clasificar`,
    JSON.stringify({ mensaje: mensaje, motor: 'eco' }),
    { headers: { 'Content-Type': 'application/json' } },
  );
  check(respuesta, { 'status 200': (r) => r.status === 200 });
  sleep(0.1);
}