"""Draws architecture.svg and deploy.svg, the README's diagrams, next to this file.

Edit the coordinates here and run `uv run python docs/diagrams.py` from infra/;
check the result in a browser before committing it.
"""

from html import escape
from pathlib import Path

FONT = (
    "-apple-system, BlinkMacSystemFont, 'Segoe UI', Inter, Helvetica, Arial, sans-serif"
)
INK = "#16191f"
MUTED = "#5f6b7a"
LINE = "#545b64"

PURPLE = "#8c4fff"  # networking and content delivery
ORANGE = "#ed7100"  # compute and containers
GREEN = "#7aa116"  # storage
TEAL = "#00a4a6"
MAGENTA = "#c925d1"  # database
RED = "#dd344c"  # security
PINK = "#e7157b"  # management
NAVY = "#232f3e"
GRAY = "#7d8998"


def head(width: int, height: int, title: str) -> list[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="{FONT}" role="img">',
        f"<title>{escape(title)}</title>",
        "<defs>",
        '<filter id="shadow" x="-10%" y="-10%" width="120%" height="140%">'
        '<feDropShadow dx="0" dy="1.5" stdDeviation="2" flood-color="#0f1b2d" '
        'flood-opacity="0.12"/></filter>',
        f'<marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
        f'markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" '
        f'fill="{LINE}"/></marker>',
        "</defs>",
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
    ]


def group(
    x: int,
    y: int,
    w: int,
    h: int,
    label: str,
    color: str,
    fill: str,
    dashed: bool = False,
    sub: str | None = None,
) -> str:
    dash = ' stroke-dasharray="6 5"' if dashed else ""
    out = (
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="{fill}" '
        f'stroke="{color}" stroke-width="1.5"{dash}/>'
        f'<text x="{x + 16}" y="{y + 24}" font-size="13" font-weight="600" '
        f'fill="{color}">{escape(label)}</text>'
    )
    if sub:
        out += (
            f'<text x="{x + 16}" y="{y + 41}" font-size="11.5" fill="{MUTED}">'
            f"{escape(sub)}</text>"
        )
    return out


def card(
    x: int, y: int, w: int, h: int, title: str, lines: list[str], color: str
) -> str:
    out = [
        f'<g filter="url(#shadow)"><rect x="{x}" y="{y}" width="{w}" height="{h}" '
        f'rx="10" fill="#ffffff" stroke="#d5dbe1"/></g>',
        f'<rect x="{x}" y="{y + 10}" width="4" height="{h - 20}" rx="2" fill="{color}"/>',
    ]
    total = 18 + 16 * len(lines)
    top = y + (h - total) / 2 + 13
    out.append(
        f'<text x="{x + 16}" y="{top}" font-size="14" font-weight="600" '
        f'fill="{INK}">{escape(title)}</text>'
    )
    for i, line in enumerate(lines):
        out.append(
            f'<text x="{x + 16}" y="{top + 18 + 16 * i}" font-size="12" '
            f'fill="{MUTED}">{escape(line)}</text>'
        )
    return "".join(out)


def path(
    d: str,
    dashed: bool = False,
    label: str | None = None,
    at: tuple[int, int] | None = None,
    anchor: str = "middle",
) -> str:
    dash = ' stroke-dasharray="5 4"' if dashed else ""
    out = (
        f'<path d="{d}" fill="none" stroke="{LINE}" stroke-width="1.6" '
        f'stroke-linejoin="round"{dash} marker-end="url(#arrow)"/>'
    )
    if label and at:
        out += (
            f'<text x="{at[0]}" y="{at[1]}" font-size="11.5" fill="{INK}" '
            f'text-anchor="{anchor}" stroke="#ffffff" stroke-width="4" '
            f'paint-order="stroke" stroke-linejoin="round">{escape(label)}</text>'
        )
    return out


def heading(title: str, sub: str) -> str:
    return (
        f'<text x="24" y="40" font-size="22" font-weight="700" fill="{INK}">'
        f"{escape(title)}</text>"
        f'<text x="24" y="62" font-size="13" fill="{MUTED}">{escape(sub)}</text>'
    )


def legend(x: int, y: int) -> str:
    return (
        f'<line x1="{x}" y1="{y}" x2="{x + 34}" y2="{y}" stroke="{LINE}" '
        f'stroke-width="1.6" marker-end="url(#arrow)"/>'
        f'<text x="{x + 44}" y="{y + 4}" font-size="12" fill="{MUTED}">request path</text>'
        f'<line x1="{x + 150}" y1="{y}" x2="{x + 184}" y2="{y}" stroke="{LINE}" '
        f'stroke-width="1.6" stroke-dasharray="5 4" marker-end="url(#arrow)"/>'
        f'<text x="{x + 194}" y="{y + 4}" font-size="12" fill="{MUTED}">'
        f"when containers start, and their logs</text>"
    )


def architecture() -> str:
    s = head(
        1240, 940, "Draft Detective on AWS: the architecture one Pulumi stack deploys"
    )
    s.append(heading("Draft Detective on AWS", "What one Pulumi stack creates"))

    # Containers, outermost first
    s.append(
        group(
            200,
            195,
            200,
            320,
            "CloudFront",
            PURPLE,
            "#f7f3ff",
            sub="HTTPS, no caching, VPC origins",
        )
    )
    s.append(group(430, 90, 790, 700, "AWS region", GRAY, "none", dashed=True))
    s.append(
        group(
            450,
            125,
            560,
            645,
            "VPC  ·  10.40.0.0/16  ·  2 availability zones",
            PURPLE,
            "#fbf9ff",
        )
    )
    s.append(group(468, 175, 524, 490, "Private subnets", TEAL, "#eff9f9"))
    s.append(group(468, 680, 524, 80, "Public subnets", GREEN, "#f5f9ee"))
    s.append(
        group(
            676,
            210,
            298,
            340,
            "EC2 instance  ·  m7g.xlarge",
            ORANGE,
            "#fff8f1",
            sub="Auto Scaling group of exactly 1",
        )
    )
    s.append(group(692, 262, 266, 274, "ECS task", ORANGE, "#ffffff", dashed=True))

    # Cards
    s.append(
        card(20, 325, 156, 90, "Users", ["Browser, Word add-in", "MCP clients"], NAVY)
    )
    s.append(card(215, 262, 170, 66, "Frontend", ["<web>.cloudfront.net"], PURPLE))
    s.append(card(215, 410, 170, 66, "API", ["<api>.cloudfront.net"], PURPLE))
    s.append(
        card(
            480,
            285,
            150,
            124,
            "Load balancer",
            [":80 → frontend", ":8000 → API", "internal: no public IP"],
            PURPLE,
        )
    )
    s.append(card(750, 688, 150, 62, "NAT gateway", ["outbound traffic"], PURPLE))
    s.append(card(708, 292, 234, 56, "migrate", ["migrations, then exits"], ORANGE))
    s.append(card(708, 362, 234, 56, "frontend", ["Next.js"], ORANGE))
    s.append(card(708, 464, 234, 56, "api", ["FastAPI"], ORANGE))
    s.append(card(676, 575, 144, 66, "RDS", ["Postgres 16"], MAGENTA))
    s.append(card(830, 575, 144, 66, "EFS", ["/app/uploads"], GREEN))
    s.append(card(1040, 230, 164, 66, "ECR", ["api, frontend images"], ORANGE))
    s.append(
        card(1040, 336, 164, 78, "Secrets Manager", ["app-secrets", "generated"], RED)
    )
    s.append(
        card(
            1040,
            460,
            164,
            78,
            "CloudWatch",
            ["logs, metrics,", "dashboard, alarms"],
            PINK,
        )
    )
    s.append(
        card(
            744,
            820,
            162,
            84,
            "Outside services",
            ["Model APIs, Langfuse", "Google, Microsoft"],
            GRAY,
        )
    )

    # Request path
    s.append(path("M176 355 H195 V295 H213"))
    s.append(path("M176 385 H195 V443 H213"))
    s.append(path("M385 295 H440 V330 H478"))
    s.append(path("M385 443 H440 V385 H478"))
    s.append(path("M630 330 H664 V390 H706"))
    s.append(path("M630 385 H652 V492 H706"))
    s.append(
        path("M825 418 V462", label="http://api:8000", at=(836, 444), anchor="start")
    )
    s.append(path("M748 520 V573"))
    s.append(path("M902 520 V573"))
    s.append(path("M825 520 V686"))
    s.append(path("M825 750 V818"))

    # At start, and logs
    s.append(path("M1040 263 H960", dashed=True, label="images", at=(1000, 256)))
    s.append(path("M1040 375 H960", dashed=True, label="env vars", at=(1000, 368)))
    s.append(path("M960 493 H1038", dashed=True, label="logs", at=(1000, 486)))

    s.append(legend(160, 870))
    s.append("</svg>")
    return "\n".join(s)


def deploy() -> str:
    s = head(880, 500, "How a deploy works")
    s.append(
        heading(
            "How a deploy works",
            "pulumi up runs on a laptop or a CI runner; people edit the app keys",
        )
    )

    s.append(card(24, 200, 190, 84, "pulumi up", ["a laptop or CI"], NAVY))
    s.append(card(330, 96, 230, 60, "Docker", ["builds both images"], ORANGE))
    s.append(card(640, 96, 216, 60, "ECR", ["image repositories"], ORANGE))
    s.append(card(330, 176, 230, 60, "S3 bucket", ["Pulumi's state"], GREEN))
    s.append(card(330, 256, 230, 60, "KMS key", ["encrypts stack config"], RED))
    s.append(
        card(
            330,
            336,
            526,
            60,
            "AWS resources",
            ["network, CloudFront, load balancer, instance, ECS, RDS, EFS, secrets"],
            PURPLE,
        )
    )

    for y, label in [
        (126, "build"),
        (206, "read, write"),
        (286, "decrypt"),
        (366, "apply"),
    ]:
        s.append(path(f"M214 242 H250 V{y} H328", label=label, at=(290, y - 7)))
    s.append(path("M560 126 H638", label="push", at=(599, 119)))

    s.append(
        f'<line x1="24" y1="420" x2="856" y2="420" stroke="#d5dbe1" stroke-dasharray="4 4"/>'
        f'<text x="24" y="412" font-size="11.5" fill="{MUTED}">Outside Pulumi</text>'
    )
    s.append(card(24, 428, 190, 60, "People", ["in the AWS console"], NAVY))
    s.append(
        card(640, 428, 216, 60, "Secrets Manager", ["dd-<stack>/app-secrets"], RED)
    )
    s.append(
        path(
            "M214 458 H638",
            label="edit the app keys; Pulumi never sees them",
            at=(426, 451),
        )
    )
    s.append("</svg>")
    return "\n".join(s)


if __name__ == "__main__":
    out = Path(__file__).parent
    (out / "architecture.svg").write_text(architecture())
    (out / "deploy.svg").write_text(deploy())
