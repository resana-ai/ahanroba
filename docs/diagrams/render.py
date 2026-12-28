from pathlib import Path

from diagrams import Cluster, Diagram, Edge
from diagrams.custom import Custom
from diagrams.generic.compute import Rack
from diagrams.generic.storage import Storage
from diagrams.k8s.clusterconfig import HPA
from diagrams.k8s.compute import Deploy, Job
from diagrams.k8s.network import Ingress, Netpol, Service
from diagrams.k8s.podconfig import CM, Secret
from diagrams.onprem.client import Users
from diagrams.onprem.database import PostgreSQL, Qdrant
from diagrams.onprem.inmemory import Redis
from diagrams.onprem.network import Envoy
from diagrams.onprem.queue import Kafka
from diagrams.programming.framework import Fastapi, React

ROOT = Path(__file__).resolve().parents[2]
MEDIA = ROOT / "docs" / "media"
BRAND = ROOT / "docs" / "brand"
INK = "#0B1020"
COPPER = "#FF9A4D"
SKY = "#38BDF8"
VIOLET = "#8B5CF6"
GRAPH = {
    "bgcolor": "white",
    "pad": "0.4",
    "fontname": "Vazirmatn,Inter,sans-serif",
    "fontsize": "16",
}
NODE = {"fontname": "Vazirmatn,Inter,sans-serif", "fontsize": "12"}


def cluster(label: str, color: str) -> dict[str, str]:
    return {
        "label": label,
        "bgcolor": f"{color}14",
        "pencolor": color,
        "fontcolor": INK,
        "style": "rounded",
    }


def architecture() -> None:
    with Diagram(
        "Ahanroba — services and data flow",
        filename=str(MEDIA / "architecture"),
        outformat="png",
        show=False,
        direction="LR",
        graph_attr=GRAPH,
        node_attr=NODE,
    ):
        people = Users("Recruiters\nhiring managers")
        candidates = Users("Candidates\n(preference page)")
        agents = Users("AI agents\n(MCP clients)")
        with Cluster("Ahanroba", graph_attr=cluster("Ahanroba (آهنربا)", COPPER)):
            web = React("web\nNext.js BFF")
            api = Fastapi("api\ntalent · campaigns\nmissions · MCP")
            search = Fastapi("search\nhybrid NL search")
            importer = Fastapi("import worker\nCV · sheets · ATS")
            agent = Fastapi("agent worker\nsourcing missions")
        with Cluster("Data", graph_attr=cluster("Data", SKY)):
            pg = PostgreSQL("Postgres\nRLS per org")
            kv = Redis("Valkey\n(Redis protocol)")
            os_ = Rack("OpenSearch\nBM25")
            qd = Qdrant("Qdrant\nvectors")
            s3 = Storage("S3\nSSE files")
            bus = Kafka("Redpanda\n(Kafka API)\nCloudEvents")
        with Cluster("Resana Core", graph_attr=cluster("Resana Core (Platform API v1)", VIOLET)):
            core = Custom(
                "OIDC · orgs · billing\ncomms · AI gateway\ndocuments · network",
                str(BRAND / "resana-icon-512.png"),
            )
        people >> Edge(color=COPPER) >> web
        candidates >> Edge(color=COPPER) >> web
        agents >> Edge(color=COPPER, label="MCP") >> api
        web >> Edge(color=INK, label="/api") >> api
        api >> Edge(color=INK) >> search
        api >> Edge(color=SKY) >> [pg, kv, s3]
        search >> Edge(color=SKY) >> [os_, qd, kv]
        importer >> Edge(color=SKY) >> s3
        agent >> Edge(color=SKY) >> pg
        [api, search, importer, agent] >> Edge(color=VIOLET, style="dashed", label="events") >> bus
        [api, search, importer, agent] >> Edge(color=VIOLET) >> core


def deployment() -> None:
    with Diagram(
        "Ahanroba on Kubernetes",
        filename=str(MEDIA / "deployment"),
        outformat="png",
        show=False,
        direction="LR",
        graph_attr=GRAPH,
        node_attr=NODE,
    ):
        gateway = Envoy("Envoy Gateway\nHTTPRoute")
        with Cluster(
            "namespace ahanroba", graph_attr=cluster("namespace: ahanroba · PSS restricted", COPPER)
        ):
            route = Ingress("ahanroba.resana.ai")
            policy = Netpol("default deny")
            config = CM("config")
            secrets = Secret("ExternalSecret\n(Vault)")
            migrate = Job("migrate\npre-upgrade hook")
            with Cluster("serving", graph_attr=cluster("HPA on CPU", SKY)):
                web = Deploy("web")
                api = Deploy("api")
                search = Deploy("search")
                scale = HPA("HPA")
            with Cluster("workers", graph_attr=cluster("KEDA on Kafka lag", VIOLET)):
                workers = [
                    Deploy("api-worker"),
                    Deploy("search-worker"),
                    Deploy("import"),
                    Deploy("agent"),
                ]
            pg = PostgreSQL("CloudNativePG\n3 instances + pooler")
            svc = Service("services")
        gateway >> route >> svc >> [web, api]
        web >> api >> search
        scale >> [web, api, search]
        migrate >> pg
        [api, search] >> pg
        workers[0] >> pg
        config - secrets
        policy - svc


def main() -> None:
    MEDIA.mkdir(parents=True, exist_ok=True)
    architecture()
    deployment()


if __name__ == "__main__":
    main()
