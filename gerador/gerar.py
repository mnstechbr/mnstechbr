"""Gera as imagens animadas do perfil do GitHub (pasta saida/).

Roda todo dia pelo GitHub Actions. Tudo que aparece com número vem de dados reais:
- calendário de contribuições (API GraphQL do GitHub, com reserva lendo a página pública);
- data do último envio de cada projeto público (API REST);
- atividades públicas recentes (API REST de eventos).

Uso local com dados de teste:  python gerador/gerar.py --teste
"""

from __future__ import annotations

import base64
import datetime as dt
import io
import json
import math
import os
import re
import sys
import urllib.request
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

from fontTools import subset
from fontTools.ttLib import TTFont

USUARIO = "mnstechbr"
RAIZ = Path(__file__).resolve().parent.parent
SAIDA = RAIZ / "saida"
FUSO = ZoneInfo("America/Sao_Paulo")

# Cores da marca MNS Tech (mesmas do site, styles/tokens.css).
BG = "#0a0b0a"
SURFACE = "#0f110e"
LINE = "#2a2e27"
GRID = "#1f231c"
TEXT = "#e8ede4"
MUTED = "#9aa294"
ACCENT = "#c8ff3e"
ACCENT2 = "#4be3ff"
WARM = "#ffb454"

LARGURA = 860
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
MESES_LONGOS = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
                "agosto", "setembro", "outubro", "novembro", "dezembro"]

PROJETOS = [
    # (nome exibido, link, repositório público ou None, status, descrição)
    ("mnstech.com.br", "https://mnstech.com.br", None, "no ar", "Site da empresa, com assistente de IA"),
    ("KPassword", "https://github.com/mnstechbr/KPassword", "KPassword", "código aberto",
     "Cofre de senhas e chaves de API pro computador"),
    ("KOMA", "https://github.com/mnstechbr/KOMA", "KOMA", "código aberto",
     "Biblioteca de mangá que traduz os balões com IA"),
    ("Cube Vision", "https://cubevision.vercel.app", "cubevision", "no ar",
     "3D holográfico controlado com as mãos pela webcam"),
    ("Quimera", "https://github.com/mnstechbr/Quimera", "Quimera", "código aberto",
     "Método pra trabalhar com várias IAs no mesmo projeto"),
    ("Quitéria", "https://oiquiteria.com.br", None, "produto", "Produto comercial (código fechado)"),
]

LINGUAGENS = ["TypeScript", "Python", "Rust", "Java", "SQL", "Shell", "Dockerfile", "APL"]
FERRAMENTAS = "Next.js · Node.js · PostgreSQL · Docker · Linux · Claude · OpenAI · DeepSeek · Ollama"


# ---------------------------------------------------------------- dados

def _get(url: str, dados: bytes | None = None) -> bytes:
    cab = {"User-Agent": "perfil-mnstech", "Accept": "application/vnd.github+json"}
    token = os.environ.get("GITHUB_TOKEN")
    if token and "api.github.com" in url:
        cab["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=dados, headers=cab)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def calendario() -> list[tuple[dt.date, int]]:
    """Lista (dia, contribuições) do último ano.

    Lê a página pública do perfil, que conta também as contribuições em projetos
    privados (a API com o token do Actions só enxerga as públicas). Se a página
    mudar de formato, usa a API como reserva.
    """
    try:
        html = _get(f"https://github.com/users/{USUARIO}/contributions").decode()
        ids = {}
        for td in re.findall(r"<td[^>]*data-date=[^>]*>", html):
            data = re.search(r'data-date="(\d{4}-\d\d-\d\d)"', td)
            id_ = re.search(r'id="([^"]+)"', td)
            if data and id_:
                ids[id_.group(1)] = data.group(1)
        dicas = dict(re.findall(r'<tool-tip[^>]*for="([^"]+)"[^>]*>([^<]*)</tool-tip>', html))
        dias = []
        for id_, data in ids.items():
            m = re.match(r"(\d[\d,]*)", dicas.get(id_, "").strip())
            dias.append((dt.date.fromisoformat(data), int(m.group(1).replace(",", "")) if m else 0))
        dias.sort()
        if len(dias) > 300 and any(c for _, c in dias):
            print(f"calendário via página pública: {sum(c for _, c in dias)} contribuições")
            return dias
        print("página pública sem dados reconhecíveis")
    except Exception as e:  # noqa: BLE001
        print("página pública falhou:", e)
    consulta = {"query": """query($u:String!){user(login:$u){contributionsCollection{
        contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}""",
                "variables": {"u": USUARIO}}
    r = json.loads(_get("https://api.github.com/graphql", json.dumps(consulta).encode()))
    semanas = r["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    dias = [(dt.date.fromisoformat(d["date"]), d["contributionCount"])
            for s in semanas for d in s["contributionDays"]]
    print(f"calendário via GraphQL (só públicas): {sum(c for _, c in dias)} contribuições")
    return dias


def envios() -> dict[str, dt.datetime]:
    out = {}
    for _, _, repo, _, _ in PROJETOS:
        if not repo:
            continue
        try:
            r = json.loads(_get(f"https://api.github.com/repos/{USUARIO}/{repo}"))
            out[repo] = dt.datetime.fromisoformat(r["pushed_at"].replace("Z", "+00:00"))
        except Exception as e:  # noqa: BLE001
            print("sem data de", repo, e)
    return out


def eventos() -> list[dict]:
    try:
        return json.loads(_get(f"https://api.github.com/users/{USUARIO}/events/public?per_page=100"))
    except Exception as e:  # noqa: BLE001
        print("sem eventos:", e)
        return []


def dados_teste():
    hoje = dt.date.today()
    dias = []
    for i in range(371):
        d = hoje - dt.timedelta(days=370 - i)
        c = 0 if i < 220 else int(abs(math.sin(i * 1.7)) * (8 if i < 300 else 30))
        dias.append((d, c))
    agora = dt.datetime.now(dt.timezone.utc)
    env = {"KPassword": agora - dt.timedelta(days=18), "KOMA": agora - dt.timedelta(days=16),
           "cubevision": agora - dt.timedelta(days=7), "Quimera": agora - dt.timedelta(days=31)}
    ev = [{"type": "PushEvent", "repo": {"name": "mnstechbr/cubevision"},
           "created_at": (agora - dt.timedelta(days=7)).isoformat()}]
    return dias, env, ev


# ---------------------------------------------------------------- fontes

_FONTES = {"mono": RAIZ / "assets/fontes/JetBrainsMono.woff2",
           "titulo": RAIZ / "assets/fontes/SpaceGrotesk.woff2"}


def fonte_css(textos: dict[str, str]) -> str:
    """@font-face com só as letras usadas, embutidas na própria imagem."""
    css = []
    for chave, texto in textos.items():
        f = TTFont(_FONTES[chave])
        opcoes = subset.Options()
        opcoes.flavor = "woff2"
        opcoes.layout_features = ["*"]
        sub = subset.Subsetter(opcoes)
        sub.populate(text=texto + " ")
        sub.subset(f)
        buf = io.BytesIO()
        f.flavor = "woff2"
        f.save(buf)
        b64 = base64.b64encode(buf.getvalue()).decode()
        nome = "MNSMono" if chave == "mono" else "MNSTitulo"
        css.append(f"@font-face{{font-family:{nome};src:url(data:font/woff2;base64,{b64}) format('woff2');"
                   f"font-weight:300 800}}")
    return "".join(css)


MONO = "MNSMono,'JetBrains Mono',ui-monospace,Menlo,Consolas,monospace"
TITULO = "MNSTitulo,'Space Grotesk','Segoe UI',sans-serif"


def svg(largura: int, altura: int, corpo: str, textos: dict[str, str], estilo: str = "",
        titulo: str = "") -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{largura}" height="{altura}" '
            f'viewBox="0 0 {largura} {altura}" role="img" aria-label="{escape(titulo)}">'
            f'<title>{escape(titulo)}</title>'
            f'<style>{fonte_css(textos)}'
            f'.m{{font-family:{MONO}}}.t{{font-family:{TITULO}}}'
            f'@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}'
            f'{estilo}</style>{corpo}</svg>')


def salvar(nome: str, conteudo: str) -> None:
    SAIDA.mkdir(exist_ok=True)
    (SAIDA / nome).write_text(conteudo, encoding="utf-8")
    print(f"saida/{nome}: {len(conteudo) // 1024} KB")


def num(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def quando(momento: dt.datetime, agora: dt.datetime) -> str:
    dias = (agora.astimezone(FUSO).date() - momento.astimezone(FUSO).date()).days
    if dias <= 0:
        return "hoje"
    if dias == 1:
        return "ontem"
    if dias < 7:
        return f"há {dias} dias"
    if dias < 30:
        s = dias // 7
        return f"há {s} semana" + ("s" if s > 1 else "")
    m = dias // 30
    return f"há {m} {'mês' if m == 1 else 'meses'}"


# ---------------------------------------------------------------- 1. topo: Pixel + terminal

def topo(total_ano: int, mes_n: int, mes_nome: str) -> str:
    L, A = LARGURA, 250
    fs, cw = 15, 9.0  # JetBrains Mono: largura do caractere = 0,6 em
    tx, ty, tw = 196, 14, L - 196 - 8
    prompt = "jean@mnstech:~$ "
    linhas = [
        ("cmd", "whoami"),
        ("out", [("Jean Vitor · fundador da ", MUTED), ("MNS Tech", ACCENT2), (" · Campinas/SP", MUTED)]),
        ("cmd", "cat foco.txt"),
        ("out", [("IA que trabalha de verdade + sistemas antigos trazidos pro presente", MUTED)]),
        ("cmd", "uptime"),
        ("out", [(num(total_ano), ACCENT2), (" contribuições no último ano · ", MUTED),
                 (num(mes_n), ACCENT2), (f" só em {mes_nome}", MUTED)]),
    ]
    ciclo = 18.0
    t = 0.6
    corpo = [f'<rect x="{tx}" y="{ty}" width="{tw}" height="{A - ty - 8}" rx="10" fill="{BG}" stroke="{LINE}"/>',
             f'<line x1="{tx}" y1="{ty + 34}" x2="{tx + tw}" y2="{ty + 34}" stroke="{LINE}"/>',
             # ícone >_ da marca
             f'<g transform="translate({tx + 14},{ty + 9}) scale(0.5)"><rect width="32" height="32" rx="7" fill="{ACCENT}"/>'
             f'<path d="M8 9.5 14.5 16 8 22.5" fill="none" stroke="{BG}" stroke-width="3.4" stroke-linecap="square"/>'
             f'<rect x="16.5" y="19.8" width="8.5" height="3.4" fill="{BG}"/></g>',
             f'<text class="m" x="{tx + 40}" y="{ty + 22}" font-size="12" fill="{MUTED}">jean@mnstech: ~</text>',
             f'<clipPath id="tela"><rect x="{tx + 1}" y="{ty + 35}" width="{tw - 2}" height="{A - ty - 45}"/></clipPath>']
    estilo = []
    textos_mono = prompt + "jean@mnstech: ~"
    y0 = ty + 62
    passo = 24
    capas = []
    for i, (tipo, conteudo) in enumerate(linhas):
        y = y0 + i * passo
        x = tx + 20
        if tipo == "cmd":
            corpo.append(f'<text class="m" x="{x}" y="{y}" font-size="{fs}" fill="{ACCENT}">{escape(prompt)}'
                         f'<tspan fill="{TEXT}">{escape(conteudo)}</tspan></text>')
            n = len(prompt) + len(conteudo)
            textos_mono += conteudo
            dur = len(conteudo) * 0.09 + 0.15
            passos = len(conteudo)
            ini_x = x + len(prompt) * cw  # o prompt aparece de uma vez, o comando é digitado
            capas.append((i, ini_x - len(prompt) * cw, len(prompt) * cw, t, 0.05, 1, tw))
            capas.append((i, ini_x, len(conteudo) * cw + 2, t + 0.25, dur, passos, len(conteudo) * cw + 2))
            t += 0.25 + dur + 0.35
        else:
            partes = "".join(f'<tspan fill="{c}">{escape(s)}</tspan>' for s, c in conteudo)
            corpo.append(f'<text class="m" x="{x}" y="{y}" font-size="{fs}">{partes}</text>')
            texto = "".join(s for s, _ in conteudo)
            textos_mono += texto
            capas.append((i, x, len(texto) * cw + 2, t, 0.35, 4, len(texto) * cw + 2))
            t += 0.35 + 0.8
    # cursor piscando na última linha
    yc = y0 + len(linhas) * passo
    corpo.append(f'<text class="m" x="{tx + 20}" y="{yc}" font-size="{fs}" fill="{ACCENT}">{escape(prompt)}</text>')
    corpo.append(f'<rect class="cur" x="{tx + 20 + len(prompt) * cw}" y="{yc - 13}" width="9" height="17" fill="{ACCENT}"/>')
    estilo.append(".cur{animation:pisca 1s steps(1) infinite}@keyframes pisca{50%{opacity:0}}")
    # capas que escondem o texto e deslizam para a direita (efeito de digitação)
    g = ['<g clip-path="url(#tela)">']
    for k, (i, x, w, ini, dur, passos, dist) in enumerate(capas):
        y = y0 + i * passo
        a, b = ini / ciclo * 100, (ini + dur) / ciclo * 100
        estilo.append(
            f"@keyframes c{k}{{0%,{a:.2f}%{{transform:translateX(0);animation-timing-function:steps({passos},end)}}"
            f"{b:.2f}%,96%{{transform:translateX({dist:.1f}px)}}96.01%,100%{{transform:translateX(0)}}}}"
            f".cv{k}{{animation:c{k} {ciclo}s infinite}}")
        g.append(f'<rect class="cv cv{k}" x="{x - 1:.1f}" y="{y - 17}" width="{w + 1:.1f}" height="23" fill="{BG}"/>')
    g.append("</g>")
    corpo += g
    estilo.append("@media (prefers-reduced-motion:reduce){.cv{display:none}}")

    # Pixel acenando (4 quadros que se revezam)
    seq = [0, 1, 2, 3, 2, 3, 2, 1]
    quadros = []
    for q in range(4):
        b64 = base64.b64encode((RAIZ / f"assets/pixel/quadro{q}.png").read_bytes()).decode()
        quadros.append(f'<image class="q{q}" x="16" y="{A - 172}" width="160" height="160" '
                       f'href="data:image/png;base64,{b64}"/>')
        visiveis = [j for j, s in enumerate(seq) if s == q]
        pontos = []
        for j in range(len(seq)):
            ini, fim = j / len(seq) * 100, (j + 1) / len(seq) * 100
            op = 1 if j in visiveis else 0
            pontos.append(f"{ini:.2f}%{{opacity:{op}}}")
        estilo.append(f"@keyframes p{q}{{{''.join(pontos)}}}.q{q}{{animation:p{q} .96s steps(1,end) infinite;"
                      f"opacity:{1 if q == 0 else 0}}}")
    corpo.append(f'<g class="px">{"".join(quadros)}</g>')
    balao = "oi! eu sou o Pixel"
    bw = len(balao) * 7.2 + 18
    corpo.append(f'<g><rect x="24" y="{A - 214}" width="{bw:.0f}" height="26" rx="6" fill="{ACCENT}"/>'
                 f'<path d="M44 {A - 189} l6 7 l6 -7 z" fill="{ACCENT}"/>'
                 f'<text class="m" x="33" y="{A - 196}" font-size="12" fill="{BG}" font-weight="600">{balao}</text></g>')
    textos_mono += balao
    return svg(L, A, "".join(corpo), {"mono": textos_mono}, "".join(estilo),
               "Terminal: Jean Vitor, fundador da MNS Tech. Pixel, o mascote, acena.")


# ---------------------------------------------------------------- 2. batimento

def batimento(dias: list[tuple[dt.date, int]]) -> str:
    L, A = LARGURA, 230
    # semanas de domingo a sábado, como o GitHub
    semanas: list[tuple[dt.date, int]] = []
    for d, c in dias:
        if not semanas or d.weekday() == 6:
            semanas.append((d, 0))
        semanas[-1] = (semanas[-1][0], semanas[-1][1] + c)
    total = sum(c for _, c in dias)
    maior = max((c for _, c in semanas), default=0) or 1
    i_maior = max(range(len(semanas)), key=lambda i: semanas[i][1])
    esq, dir_, topo_, base = 24, L - 24, 74, 182
    passo = (dir_ - esq) / len(semanas)
    d = f"M{esq} {base}"
    pico = (esq, base)
    for i, (_, c) in enumerate(semanas):
        x = esq + i * passo
        amp = (base - topo_) * math.sqrt(c / maior)  # raiz: semanas fracas ainda aparecem
        if c == 0:
            d += f" L{x + passo:.1f} {base}"
            continue
        pts = [(.30, 0), (.42, amp * .16), (.55, -amp), (.68, amp * .26), (.80, 0), (1, 0)]
        for fx, dy in pts:
            d += f" L{x + passo * fx:.1f} {base + dy:.1f}" if dy >= 0 else f" L{x + passo * fx:.1f} {base + dy:.1f}"
        if i == i_maior:
            pico = (x + passo * .55, base - amp)
    corpo = [f'<rect x=".5" y=".5" width="{L - 1}" height="{A - 1}" rx="10" fill="{BG}" stroke="{LINE}"/>',
             '<defs><filter id="brilho" x="-20%" y="-60%" width="140%" height="220%">'
             '<feGaussianBlur stdDeviation="2.2" result="b"/><feMerge><feMergeNode in="b"/>'
             '<feMergeNode in="SourceGraphic"/></feMerge></filter></defs>']
    for y in range(topo_, base + 1, 27):
        corpo.append(f'<line x1="{esq}" x2="{dir_}" y1="{y}" y2="{y}" stroke="{GRID}"/>')
    textos = "sinal vital · últimos 12 meses contribuições semana mais forte · 0123456789."
    # rótulos dos meses
    ultimo = None
    for i, (d0, _) in enumerate(semanas):
        if d0.month != ultimo and i < len(semanas) - 2:
            ultimo = d0.month
            corpo.append(f'<text class="m" x="{esq + i * passo + 2:.1f}" y="{base + 28}" font-size="11" '
                         f'fill="{MUTED}">{MESES[d0.month - 1]}</text>')
            textos += MESES[d0.month - 1]
    corpo.append(f'<path d="{d}" fill="none" stroke="{ACCENT}" stroke-width="1" opacity=".18"/>')
    corpo.append(f'<path class="tr" d="{d}" pathLength="1000" fill="none" stroke="{ACCENT}" stroke-width="1.7" '
                 f'stroke-linejoin="round" filter="url(#brilho)"/>')
    corpo.append(f'<circle r="3.4" fill="{ACCENT}" filter="url(#brilho)"><animateMotion dur="7s" '
                 f'repeatCount="indefinite" path="{d}"/></circle>')
    # marca da semana mais forte
    px, py = pico
    s0 = semanas[i_maior][0]
    s1 = s0 + dt.timedelta(days=6)
    rot = f"semana mais forte · {s0.day:02d}/{s0.month:02d} a {s1.day:02d}/{s1.month:02d} · {num(semanas[i_maior][1])}"
    textos += rot
    anc = "end" if px > L / 2 else "start"
    corpo.append(f'<line x1="{px:.1f}" x2="{px:.1f}" y1="{py:.1f}" y2="{base + 6}" stroke="{ACCENT2}" '
                 f'stroke-dasharray="2 3" opacity=".75"/>')
    corpo.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3.4" fill="{ACCENT2}" filter="url(#brilho)"/>')
    corpo.append(f'<text class="m" x="{px + (-8 if anc == "end" else 8):.1f}" y="{max(py - 8, 66):.1f}" '
                 f'text-anchor="{anc}" font-size="11" fill="{ACCENT2}">{escape(rot)}</text>')
    # cabeçalho
    corpo.append(f'<text class="m" x="{esq}" y="36" font-size="12" fill="{MUTED}">sinal vital · últimos 12 meses</text>')
    corpo.append(f'<text x="{dir_}" y="40" text-anchor="end"><tspan class="t" font-size="28" font-weight="700" '
                 f'fill="{ACCENT}">{num(total)}</tspan><tspan class="m" font-size="12" fill="{MUTED}" dx="8">'
                 f'contribuições</tspan></text>')
    estilo = (".tr{stroke-dasharray:1000;animation:tr 7s linear infinite}"
              "@keyframes tr{from{stroke-dashoffset:1000}to{stroke-dashoffset:0}}")
    return svg(L, A, "".join(corpo), {"mono": textos, "titulo": num(total)}, estilo,
               f"Batimento: {num(total)} contribuições nos últimos 12 meses, semana a semana.")


# ---------------------------------------------------------------- 3. projetos

COLS = [(20, "PID"), (84, "PROJETO"), (236, "STATUS"), (384, "MEXIDO"), (512, "O QUE FAZ")]


def projetos_cabecalho() -> str:
    L, A = LARGURA, 40
    corpo = [f'<rect x=".5" y=".5" width="{L - 1}" height="{A - 1}" rx="8" fill="{SURFACE}" stroke="{LINE}"/>']
    textos = ""
    for x, t in COLS:
        corpo.append(f'<text class="m" x="{x}" y="25" font-size="12" fill="{MUTED}" letter-spacing="1">{t}</text>')
        textos += t
    textos += "$ ps aux | grep mnstech"
    return svg(L, A, "".join(corpo), {"mono": textos}, "", "Projetos")


def quebrar(texto: str, max_c: int) -> list[str]:
    linhas, atual = [], ""
    for p in texto.split():
        if len(atual) + len(p) + (1 if atual else 0) > max_c:
            linhas.append(atual)
            atual = p
        else:
            atual = f"{atual} {p}".strip()
    return linhas + [atual]


def projeto_linha(i: int, nome: str, status: str, mexido: str, desc: str, privado: bool) -> str:
    L = LARGURA
    desc_l = quebrar(desc, 36)
    A = 30 + 18 * len(desc_l)
    cor_st = WARM if status == "produto" else ACCENT
    y = 26
    corpo = [f'<rect x=".5" y=".5" width="{L - 1}" height="{A - 1}" rx="8" fill="{BG}" stroke="{LINE}"/>',
             f'<text class="m" x="{COLS[0][0]}" y="{y}" font-size="14" fill="{MUTED}">{i:04d}</text>',
             f'<text class="m" x="{COLS[1][0]}" y="{y}" font-size="14" font-weight="600" fill="{ACCENT2}">{escape(nome)}</text>',
             f'<circle class="pt" cx="{COLS[2][0] + 4}" cy="{y - 5}" r="3.6" fill="{cor_st}"/>',
             f'<text class="m" x="{COLS[2][0] + 14}" y="{y}" font-size="14" fill="{TEXT}">{escape(status)}</text>',
             f'<text class="m" x="{COLS[3][0]}" y="{y}" font-size="14" fill="{MUTED}">{escape(mexido)}</text>']
    for k, l in enumerate(desc_l):
        corpo.append(f'<text class="m" x="{COLS[4][0]}" y="{y + k * 18}" font-size="14" fill="{TEXT}">{escape(l)}</text>')
    estilo = (f".pt{{animation:pt 2.4s ease-in-out {i * .4:.1f}s infinite}}"
              "@keyframes pt{50%{opacity:.3}}")
    return svg(L, A, "".join(corpo), {"mono": f"{i:04d}{nome}{status}{mexido}{desc}"}, estilo,
               f"{nome}: {desc}")


# ---------------------------------------------------------------- 4. linguagens

def linguagens() -> str:
    L = LARGURA
    corpo = []
    textos = "$ ls ~/linguagens" + "".join(LINGUAGENS) + "ferramentas: " + FERRAMENTAS
    x0, y = 20, 34
    corpo.append(f'<text class="m" x="{x0}" y="{y}" font-size="13" fill="{MUTED}">$ ls ~/linguagens</text>')
    y += 20
    x = x0
    estilo = []
    linhas = 1
    for k, nome in enumerate(LINGUAGENS):
        w = len(nome) * 9 + 34
        if x + w > L - 20:
            x = x0
            y += 44
            linhas += 1
        cor = ACCENT if k % 2 == 0 else ACCENT2
        corpo.append(f'<g class="l{k}"><rect x="{x}" y="{y}" width="{w}" height="32" rx="6" fill="{SURFACE}" '
                     f'stroke="{LINE}"/><circle cx="{x + 14}" cy="{y + 16}" r="3.6" fill="{cor}"/>'
                     f'<text class="m" x="{x + 25}" y="{y + 21}" font-size="15" fill="{TEXT}">{nome}</text></g>')
        estilo.append(f".l{k}{{animation:entra .5s {0.3 + k * 0.18:.2f}s both}}")
        x += w + 10
    y += 32 + 28
    corpo.append(f'<text class="m" x="{x0}" y="{y}" font-size="13"><tspan fill="{MUTED}">ferramentas: </tspan>'
                 f'<tspan fill="{TEXT}">{escape(FERRAMENTAS)}</tspan></text>')
    A = y + 22
    corpo.insert(0, f'<rect x=".5" y=".5" width="{L - 1}" height="{A - 1}" rx="10" fill="{BG}" stroke="{LINE}"/>')
    estilo.append("@keyframes entra{from{opacity:0;transform:translateY(6px)}}")
    return svg(L, A, "".join(corpo), {"mono": textos}, "".join(estilo),
               "Linguagens: " + ", ".join(LINGUAGENS))


# ---------------------------------------------------------------- 5. atividade

def atividade(dias: list[tuple[dt.date, int]], evs: list[dict], agora: dt.datetime) -> str:
    L = LARGURA
    # repositórios públicos mexidos em cada dia (horário de Brasília)
    por_dia: dict[dt.date, list[str]] = {}
    for e in evs:
        if e.get("type") not in ("PushEvent", "CreateEvent", "ReleaseEvent", "PullRequestEvent", "PublicEvent"):
            continue
        quando_ = dt.datetime.fromisoformat(e["created_at"].replace("Z", "+00:00")).astimezone(FUSO).date()
        nome = e["repo"]["name"].split("/")[-1]
        if nome == USUARIO:
            continue
        por_dia.setdefault(quando_, [])
        if nome not in por_dia[quando_]:
            por_dia[quando_].append(nome)
    hoje = agora.astimezone(FUSO).date()
    linhas = []
    for d, c in sorted(dias, reverse=True):
        if c <= 0 or d > hoje:
            continue
        dd = (hoje - d).days
        rot = "hoje" if dd == 0 else "ontem" if dd == 1 else f"{d.day:02d}/{d.month:02d}"
        txt = f"{num(c)} contribuiç{'ão' if c == 1 else 'ões'}"
        repos = por_dia.get(d, [])
        linhas.append((rot, txt, ", ".join(repos[:3])))
        if len(linhas) == 5:
            break
    atualizado = agora.astimezone(FUSO)
    cab = f"atualizado em {atualizado.day:02d}/{atualizado.month:02d} às {atualizado.hour:02d}:{atualizado.minute:02d}"
    corpo = [f'<text class="m" x="20" y="32" font-size="13" fill="{MUTED}">$ tail -f atividade.log</text>',
             f'<text class="m" x="{L - 20}" y="32" font-size="12" fill="{MUTED}" text-anchor="end">{cab}</text>']
    textos = "$ tail -f atividade.log" + cab + "em nenhuma atividade nos últimos dias"
    y = 60
    estilo = []
    if not linhas:
        corpo.append(f'<text class="m" x="20" y="{y}" font-size="14" fill="{MUTED}">nenhuma atividade nos últimos dias</text>')
        y += 24
    for k, (rot, txt, repos) in enumerate(linhas):
        cor = ACCENT if k == 0 else TEXT
        extra = f'<tspan fill="{MUTED}"> em </tspan><tspan fill="{ACCENT2}" font-weight="600">{escape(repos)}</tspan>' if repos else ""
        corpo.append(f'<g class="a{k}"><text class="m" x="20" y="{y}" font-size="14" fill="{MUTED}">{rot}</text>'
                     f'<text class="m" x="104" y="{y}" font-size="14" fill="{cor}">{txt}{extra}</text></g>')
        estilo.append(f".a{k}{{animation:entra .4s {0.4 + k * 0.3:.1f}s both}}")
        textos += rot + txt + repos
        y += 24
    A = y - 2
    corpo.insert(0, f'<rect x=".5" y=".5" width="{L - 1}" height="{A - 1}" rx="10" fill="{BG}" stroke="{LINE}"/>')
    estilo.append("@keyframes entra{from{opacity:0}}")
    return svg(L, A, "".join(corpo), {"mono": textos}, "".join(estilo), "Últimas atividades")


# ---------------------------------------------------------------- 6. botões de contato

def botao(marca: str, texto: str) -> str:
    w = int((len(marca) + len(texto) + 1) * 8.4 + 34)
    A = 40
    corpo = (f'<rect x=".5" y=".5" width="{w - 1}" height="{A - 1}" rx="7" fill="{SURFACE}" stroke="{LINE}"/>'
             f'<text class="m" x="17" y="25" font-size="14"><tspan fill="{ACCENT}" font-weight="600">{escape(marca)}</tspan>'
             f'<tspan fill="{TEXT}" dx="8.4">{escape(texto)}</tspan></text>')
    return svg(w, A, corpo, {"mono": marca + texto}, "", texto)


# ---------------------------------------------------------------- principal

def main() -> None:
    teste = "--teste" in sys.argv
    agora = dt.datetime.now(dt.timezone.utc)
    if teste:
        dias, env, evs = dados_teste()
    else:
        dias, env, evs = calendario(), envios(), eventos()
    hoje = agora.astimezone(FUSO).date()
    dias = [(d, c) for d, c in dias if d <= hoje]
    total = sum(c for _, c in dias)
    mes = sum(c for d, c in dias if d.year == hoje.year and d.month == hoje.month)
    salvar("topo.svg", topo(total, mes, MESES_LONGOS[hoje.month - 1]))
    salvar("batimento.svg", batimento(dias))
    salvar("projetos-0.svg", projetos_cabecalho())
    for i, (nome, _, repo, status, desc) in enumerate(PROJETOS, 1):
        mexido = quando(env[repo], agora) if repo and repo in env else "privado"
        salvar(f"projetos-{i}.svg", projeto_linha(i, nome, status, mexido, desc, repo is None))
    salvar("linguagens.svg", linguagens())
    salvar("atividade.svg", atividade(dias, evs, agora))
    salvar("botao-site.svg", botao(">_", "mnstech.com.br"))
    salvar("botao-email.svg", botao("@", "contato@mnstech.com.br"))
    salvar("botao-linkedin.svg", botao("in", "LinkedIn"))


if __name__ == "__main__":
    main()
