"""Analizadores declarativos: Spring Boot (prioritario) y otros lenguajes, detección por prioridad y API."""
from pathlib import Path

import pytest

from app.modules.memory_graph import sync as graph_sync
def w(base: Path, files: dict[str, str]) -> Path:
    for rel, txt in files.items():
        p = base / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(txt)
    return base


def deps_of(out):
    return {(a, b) for a, b in out["deps"]}


@pytest.fixture()
def spring(tmp_path):
    j = "src/main/java/com/acme/shop"
    return w(tmp_path / "shop", {
        "pom.xml": "<project><parent><artifactId>spring-boot-starter-parent</artifactId></parent></project>",
        f"{j}/ShopApplication.java": "package com.acme.shop;\n@SpringBootApplication\npublic class ShopApplication {}",
        f"{j}/order/OrderController.java": "package com.acme.shop.order;\nimport com.acme.shop.customer.CustomerService;\nimport java.util.List;\n"
                                          "@RestController\nclass OrderController {\n @GetMapping(\"/orders\") List<String> a(){return null;}\n @PostMapping void b(){}\n}",
        f"{j}/order/OrderDto.java": "package com.acme.shop.order;\npublic record OrderDto(String id) {}",
        f"{j}/customer/CustomerService.java": "package com.acme.shop.customer;\n@Service\nclass CustomerService {}",
        f"{j}/customer/CustomerRepository.java": "package com.acme.shop.customer;\ninterface CustomerRepository extends JpaRepository<Customer, Long> {}",
        f"{j}/customer/Customer.java": "package com.acme.shop.customer;\n@Entity\nclass Customer {}",
        f"{j}/config/SecurityConfig.java": "package com.acme.shop.config;\n@Configuration\n@EnableWebSecurity\nclass SecurityConfig {}",
        "src/test/java/com/acme/shop/order/OrderControllerTest.java": "class OrderControllerTest {}",
    })


def test_spring_boot(spring):
    assert graph_sync.detect_all(spring)[0] == "spring-boot"  # antes que «java» genérico
    assert "java" in graph_sync.detect_all(spring)
    out = graph_sync.analyze_project(spring)
    f = out["features"]
    assert out["analyzer"] == "spring-boot" and set(f) == {"order", "customer", "config"}
    assert ("order", "customer") in deps_of(out)
    assert f["order"]["status"] == "tested" and f["customer"]["status"] == "implemented"
    assert {"controller", "dto"} <= set(f["order"]["layers"]) and f["order"]["meta"]["endpoints"] == 2
    assert {"service", "repository", "entity"} <= set(f["customer"]["layers"])
    assert {"config", "security"} <= set(f["config"]["layers"])


def test_plain_java_descends_to_base_package(tmp_path):
    p = w(tmp_path / "lib", {"build.gradle": "plugins { id 'java' }",
                             "src/main/java/org/x/core/A.java": "package org.x.core;\nimport org.x.util.B;\nclass A {}",
                             "src/main/java/org/x/util/B.java": "package org.x.util;\nclass B {}"})
    out = graph_sync.analyze_project(p)
    assert out["analyzer"] == "java" and set(out["features"]) == {"core", "util"} and ("core", "util") in deps_of(out)


def test_go_rust_laravel_django_dotnet_c(tmp_path):
    go = w(tmp_path / "go", {"go.mod": "module github.com/acme/app",
                             "internal/users/users.go": 'package users\nimport (\n  "fmt"\n  "github.com/acme/app/internal/billing"\n)',
                             "internal/billing/billing.go": "package billing", "internal/billing/billing_test.go": "package billing"})
    out = graph_sync.analyze_project(go)
    assert out["analyzer"] == "go" and ("users", "billing") in deps_of(out) and out["features"]["billing"]["status"] == "tested"

    rs = w(tmp_path / "rs", {"Cargo.toml": "[package]", "src/main.rs": "mod users;",
                             "src/users.rs": "use crate::billing::charge;", "src/billing/mod.rs": "#[cfg(test)]\nmod tests {}"})
    out = graph_sync.analyze_project(rs)
    assert out["analyzer"] == "rust" and ("users", "billing") in deps_of(out) and out["features"]["billing"]["has_tests"]

    lv = w(tmp_path / "lv", {"artisan": "", "composer.json": "{}", "package.json": "{}",
                             "app/Http/Controllers/OrderController.php": "<?php\nuse App\\Services\\Billing;\nclass OrderController extends Controller {}",
                             "app/Services/Billing.php": "<?php class Billing {}", "routes/web.php": "<?php"})
    out = graph_sync.analyze_project(lv)
    assert out["analyzer"] == "laravel" and ("Http", "Services") in deps_of(out)  # Laravel gana a JS

    dj = w(tmp_path / "dj", {"manage.py": "", "requirements.txt": "django",
                             "orders/apps.py": "", "orders/models.py": "from customers.models import Customer\nclass Order(models.Model): pass",
                             "customers/apps.py": "", "customers/models.py": "class Customer(models.Model): pass", "customers/tests.py": ""})
    out = graph_sync.analyze_project(dj)
    assert out["analyzer"] == "django" and ("orders", "customers") in deps_of(out) and out["features"]["customers"]["status"] == "tested"

    net = w(tmp_path / "net", {"Shop.sln": "", "src/Shop.Api/Shop.Api.csproj": "<Project/>",
                               "src/Shop.Api/OrdersController.cs": "using Shop.Domain.Orders;\n[ApiController]\nclass OrdersController : ControllerBase { [HttpGet] public void A(){} }",
                               "src/Shop.Domain/Shop.Domain.csproj": "<Project/>", "src/Shop.Domain/Orders/Order.cs": "namespace Shop.Domain.Orders;"})
    out = graph_sync.analyze_project(net)
    assert out["analyzer"] == "dotnet" and ("Shop.Api", "Shop.Domain") in deps_of(out)
    assert out["features"]["Shop.Api"]["meta"]["endpoints"] == 1

    c = w(tmp_path / "c", {"CMakeLists.txt": "", "src/net/socket.c": '#include "util/log.h"\n', "src/util/log.h": "", "src/util/log.c": ""})
    out = graph_sync.analyze_project(c)
    assert out["analyzer"] == "c-cpp" and ("net", "util") in deps_of(out)


def test_api_list_custom_and_test(client, root, spring):
    items = client.get("/api/analyzers").json()["analyzers"]
    ids = [a["id"] for a in items]
    assert ids[:2] == ["flutter", "spring-boot"] and {"go", "rust", "dotnet", "laravel", "django", "swift"} <= set(ids)
    assert client.post("/api/projects", json={"id": "shop", "name": "Shop", "path": str(spring)}).status_code in (200, 201)
    t = client.post("/api/analyzers/test", json={"project_id": "shop"}).json()
    assert t["analyzer"] == "spring-boot" and t["detected"] and {m["name"] for m in t["modules"]} == {"order", "customer", "config"}
    # analizador propio sin guardar, probado contra el proyecto
    spec = {"id": "solo-config", "name": "Solo config", "detect": ["pom.xml"], "strategy": "dirs",
            "roots": ["src/main/java/com/acme/shop"], "extensions": [".java"]}
    t2 = client.post("/api/analyzers/test", json={"project_id": "shop", "spec": spec}).json()
    assert t2["detected"] and len(t2["modules"]) == 3
    assert client.post("/api/analyzers", json={"spec": {**spec, "imports": [{"pattern": "([", "mode": "qualified"}]}}).status_code == 400
    assert client.post("/api/analyzers", json={"spec": {**spec, "id": "flutter"}}).status_code == 409
    assert client.post("/api/analyzers", json={"spec": spec}).status_code == 201
    assert (root / "analyzers" / "solo-config.json").exists()
    assert client.get("/api/analyzers/solo-config").json()["editable"] is True
    # el proyecto puede usarlo y la red lo respeta
    assert client.patch("/api/projects/shop", json={"analyzer": "solo-config"}).status_code == 200
    s = client.post("/api/graph/sync", json={"project_id": "shop"}).json()["synced"]["shop"]
    assert s["analyzer"] == "solo-config" and s["features"] == 3
    assert client.patch("/api/projects/shop", json={"analyzer": "NO VALE"}).status_code == 422
    assert client.delete("/api/analyzers/spring-boot").status_code == 403  # los incluidos no se borran
    assert client.delete("/api/analyzers/solo-config").status_code == 200
