import http from "k6/http";
import { check } from "k6";
import { randomItem, uuidv4 } from "https://jslib.k6.io/k6-utils/1.6.0/index.js";

const session = JSON.parse(open(__ENV.SESSION || "../.load-session.json"));
const api = __ENV.API_URL || "http://localhost:8000";
const scale = Number(__ENV.SCALE || 1);
const duration = __ENV.DURATION || "2m";
const queries = [
  "Go developer in Tehran with 5 years of experience",
  "DevOps engineer with Kubernetes",
  "senior frontend engineer react remote",
  "data scientist in Shiraz",
  "product manager with e-commerce experience",
  "برنامه‌نویس Go در تهران با ۵ سال سابقه",
];

function scenario(exec, perMinute, vus) {
  return {
    executor: "constant-arrival-rate",
    exec,
    rate: Math.max(1, Math.round(perMinute * scale)),
    timeUnit: "1m",
    duration,
    preAllocatedVUs: vus,
    maxVUs: vus * 10,
  };
}

export const options = {
  scenarios: {
    reads: scenario("reads", 1200, 20),
    writes: scenario("writes", 300, 10),
    search_own: scenario("searchOwn", 90, 10),
    search_network: scenario("searchNetwork", 30, 5),
  },
  thresholds: {
    "http_req_duration{kind:read}": ["p(95)<300"],
    "http_req_duration{kind:write}": ["p(95)<800"],
    "http_req_duration{kind:search_own}": ["p(95)<1500"],
    "http_req_duration{kind:search_network}": ["p(95)<3000"],
    "http_req_failed{kind:read}": ["rate<0.001"],
    "http_req_failed{kind:write}": ["rate<0.001"],
    "http_req_failed{kind:search_own}": ["rate<0.001"],
    "http_req_failed{kind:search_network}": ["rate<0.001"],
  },
};

function headers(extra) {
  const seat = randomItem(session.seats);
  return {
    Authorization: `Bearer ${seat.token}`,
    "X-Resana-Org": seat.org_id,
    "Accept-Language": "en",
    "Content-Type": "application/json",
    ...extra,
  };
}

export function reads() {
  const path = randomItem([
    "/v1/talent?limit=25",
    `/v1/talent/${randomItem(session.talent_ids)}`,
    "/v1/pools",
    "/v1/tasks?status=open",
    "/v1/campaigns",
    "/v1/inbox",
  ]);
  const res = http.get(`${api}${path}`, {
    headers: headers(),
    tags: { kind: "read", name: path.split("?")[0].replace(/tal_[0-9A-Z]+/, "{id}") },
  });
  check(res, { "read ok": (r) => r.status === 200 });
}

function search(scope, kind) {
  const res = http.post(
    `${api}/v1/search`,
    JSON.stringify({ query: randomItem(queries), scope, limit: 25 }),
    {
      headers: headers({ "Idempotency-Key": uuidv4() }),
      tags: { kind, name: "/v1/search" },
    },
  );
  check(res, { [`${kind} ok`]: (r) => r.status === 200 });
}

export function searchOwn() {
  search("own", "search_own");
}

export function searchNetwork() {
  search("both", "search_network");
}

export function writes() {
  const res = http.post(
    `${api}/v1/talent/${randomItem(session.talent_ids)}/notes`,
    JSON.stringify({ body: `Load test note ${uuidv4().slice(0, 8)}`, visibility: "team" }),
    {
      headers: headers({ "Idempotency-Key": uuidv4() }),
      tags: { kind: "write", name: "/v1/talent/{id}/notes" },
    },
  );
  check(res, { "write ok": (r) => r.status === 201 });
}
