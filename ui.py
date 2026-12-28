"""Look of the app: animal drawings, tables, figures and chart style. No database access here."""
from base64 import b64encode
from html import escape
import os
import plotly.graph_objects as go
import streamlit as st

HERE = os.path.dirname(__file__)
INK, PETROL, SIGNAL, SAND = "#0F2A33", "#17697A", "#FF6B2C", "#E9B44C"
LABELS = {"turned_away_pct": "Turned away (%)", "avg_wait_h": "Average wait (h)", "urgent_wait_h": "Urgent wait (h)",
          "occupancy_pct": "Occupancy (%)", "doctor_load_pct": "Doctor load (%)", "staff_load_pct": "Staff load (%)",
          "waiting_exam": "Waiting for exam", "capacity": "Kennels", "gender": "Gender and age"}
CHIPS = {"needs attention": "hot", "pending": "hot", "not yet": "hot", "in care": "wait", "assigned": "wait",
         "waiting or blocked": "wait", "available": "good", "approved": "good", "completed": "good", "active": "good",
         "adopted": "done"}
CHIP_COLUMNS = ("status", "availability", "access")
COATS = {"black": "#30363D", "white": "#F6F3EE", "brown": "#8A5A3B", "orange": "#E58A3C", "grey": "#8D979E"}
BACKDROPS = ["#BFDDE3", "#FFD9C7", "#FBE5AE", "#CFE3D4"]

def readable(name):
    return LABELS.get(name, name.replace("_", " ").capitalize())

def shade(color, amount):
    """Mix a hex color with black (amount < 0) or white (amount > 0)."""
    target = 255 if amount > 0 else 0
    parts = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(c + (target - c) * abs(amount)):02x}" for c in parts)

def pet_image(species, color="", temperament="", name="", backdrop=True):
    """Draw the animal from its database record, as an image address."""
    coat = COATS.get((color or "").lower(), "#B59B84")
    ear, pale = shade(coat, .22 if color == "black" else -.2), shade(coat, .7)
    fill = BACKDROPS[sum(map(ord, name)) % len(BACKDROPS)]
    parts = [f'<rect width="120" height="120" fill="{fill}"/>'] if backdrop else []
    parts.append(f'<ellipse cx="60" cy="126" rx="37" ry="32" fill="{shade(coat, -.1)}"/>')
    if species == "dog":
        parts.append(f'<ellipse cx="60" cy="62" rx="33" ry="36" fill="{coat}"/>'
                     f'<path d="M36 32C12 30 9 70 22 84 33 82 38 62 42 42Z" fill="{ear}"/>'
                     f'<path d="M84 32c24-2 27 38 14 52-11-2-16-22-20-42Z" fill="{ear}"/>'
                     f'<ellipse cx="60" cy="80" rx="19" ry="15" fill="{pale}"/><ellipse cx="60" cy="73" rx="7" ry="5" fill="#1C2226"/>')
    elif species == "cat":
        parts.append(f'<path d="M25 56 27 20 55 36ZM95 56 93 20 65 36Z" fill="{coat}" stroke="{coat}" stroke-width="7" stroke-linejoin="round"/>'
                     f'<path d="M32 44 33 28 46 36ZM88 44 87 28 74 36Z" fill="{ear}"/><ellipse cx="60" cy="64" rx="39" ry="33" fill="{coat}"/>'
                     f'<path d="M60 33v12M50 35l2 9M70 35l-2 9" stroke="{ear}" stroke-width="4" stroke-linecap="round"/>'
                     f'<ellipse cx="51" cy="79" rx="11" ry="9" fill="{pale}"/><ellipse cx="69" cy="79" rx="11" ry="9" fill="{pale}"/>'
                     '<path d="M54 71h12l-6 7Z" fill="#C8505A" stroke="#C8505A" stroke-width="2" stroke-linejoin="round"/>'
                     f'<path d="M34 76 18 73M34 82 19 85M86 76l16-3M86 82l15 3" stroke="{shade(coat, -.45)}" stroke-width="1.6" stroke-linecap="round"/>')
    else:
        parts.append(f'<g fill="{coat}"><ellipse cx="60" cy="74" rx="23" ry="18"/><ellipse cx="30" cy="55" rx="9" ry="12"/>'
                     '<ellipse cx="49" cy="37" rx="9" ry="13"/><ellipse cx="71" cy="37" rx="9" ry="13"/><ellipse cx="90" cy="55" rx="9" ry="12"/></g>')
    if species in ("cat", "dog"):
        if temperament == "calm":
            line = "#F6F3EE" if color == "black" else "#1C2226"
            parts.append(f'<path d="M38 61q7 6 14 0M68 61q7 6 14 0" fill="none" stroke="{line}" stroke-width="3" stroke-linecap="round"/>')
        else:
            look = 2.5 if temperament == "shy" else 0
            parts += [f'<circle cx="{x}" cy="60" r="7" fill="#FFF" stroke="{shade(coat, -.3)}" stroke-width="1"/>'
                      f'<circle cx="{x + look}" cy="{60 + look * .6}" r="4.6" fill="#1C2226"/><circle cx="{x + look + 1.5}" cy="58.3" r="1.4" fill="#FFF"/>'
                      for x in (45, 75)]
        if temperament == "playful":
            parts.append('<path d="M54 85h12v6a6 6 0 0 1-12 0Z" fill="#E8707A"/>')
        parts.append('<path d="M51 82q4.5 5 9 0q4.5 5 9 0" fill="none" stroke="#1C2226" stroke-width="2.2" stroke-linecap="round"/>')
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120">{"".join(parts)}</svg>'
    return "data:image/svg+xml;base64," + b64encode(svg.encode()).decode()

def picture(row):
    return pet_image(row.get("species"), row.get("color"), row.get("temperament"), row.get("name") or "")

def cell(key, value, row):
    if key == "name" and "species" in row:
        return f'<td><div class="who"><img src="{picture(row)}" alt="">{escape(str(value))}</div></td>'
    if key in CHIP_COLUMNS or (key == "treated" and value == "not yet"):
        return f'<td><span class="rp-chip {CHIPS.get(value, "")}">{escape(str(value)).capitalize()}</span></td>'
    if isinstance(value, bool):
        return f"<td>{'Yes' if value else 'No'}</td>"
    if isinstance(value, (int, float)):
        return f'<td class="num">{value:g}</td>'
    text = escape(str(value)) if value not in (None, "") else "–"
    return f'<td class="{"keep" if len(text) <= 34 else ""}">{text}</td>'

def show(rows, hide=()):
    """Table of database rows. Every value is escaped because users type them."""
    keys = [k for k in rows[0] if k not in hide]
    numeric = {k for k in keys if all(isinstance(r[k], (int, float)) and not isinstance(r[k], bool) for r in rows)}
    head = "".join(f'<th class="{"num" if k in numeric else ""}">{readable(k)}</th>' for k in keys)
    body = "".join("<tr>" + "".join(cell(k, r[k], r) for k in keys) + "</tr>" for r in rows)
    st.html(f'<div class="rp-table" tabindex="0"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>')

def years(age):
    return f"{age or 0:g} year{'' if age == 1 else 's'}"

def pet_cards(rows, few=False):
    """few=True is one short row, so the chat page does not need scrolling."""
    cards = "".join(
        f'<div class="rp-pet"><img src="{picture(r)}" alt=""><div><b>{escape(r["name"])}</b>'
        f'<p>{escape(" ".join(str(r[k]) for k in ("color", "species") if r[k])).capitalize()}, {escape(r["gender"] or "")}</p>'
        f'<p>{years(r["age"])}, {escape(r["temperament"] or "")}</p></div></div>' for r in rows)
    st.html(f'<div class="rp-pets {"few" if few else ""}">{cards}</div>')

def figures(items, hot=None):
    """One strip of numbers. The figure named hot is the one that needs action."""
    st.html('<div class="rp-kpi">' + "".join(
        f'<div class="{"hot" if name == hot and value else ""}"><b>{value:g}</b><span>{escape(name)}</span></div>'
        for name, value in items) + "</div>")

def stock_bars(rows):
    top = max([r["stock"] for r in rows] + [1])
    st.html('<div class="rp-stock">' + "".join(
        f'<div class="{"low" if r["stock"] < 5 else ""}"><span>{escape(r["name"])}{" (low)" if r["stock"] < 5 else ""}</span>'
        f'<b>{r["stock"]}</b><i style="--w:{100 * r["stock"] / top:.0f}%"></i></div>' for r in rows) + "</div>")

def agent_path(agents):
    st.html('<div class="rp-path">Handled by ' + " → ".join(f"<span>{escape(a)}</span>" for a in agents) + "</div>")

def chart(fig, height=320):
    """Same look for every chart."""
    fig.update_layout(height=height, colorway=[PETROL, SIGNAL, SAND], paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(family="Archivo, Segoe UI, sans-serif", color=INK, size=13), title_font_size=15,
                      title_x=.02, title_xref="container", margin=dict(l=20, r=24, t=64, b=40), bargap=.32, bargroupgap=.08, hoverlabel_bgcolor="#FFF",
                      legend=dict(orientation="h", y=1.02, yanchor="bottom", x=1, xanchor="right", title_text=""))
    fig.update_xaxes(automargin=True, showgrid=False, linecolor="#CBD6DA")
    fig.update_yaxes(automargin=True, gridcolor="#E3EAEC", zeroline=False)
    st.plotly_chart(fig, theme=None, config={"displayModeBar": False})

def grouped_bars(rows, x, names):
    return go.Figure([go.Bar(name=readable(n), x=[r[x] for r in rows], y=[r[n] for r in rows], marker_cornerradius=4) for n in names])

def hero():
    pets = [("dog", "brown", "playful"), ("cat", "orange", "friendly"), ("dog", "white", "calm"), ("cat", "grey", "shy")]
    row = "".join(f'<img src="{pet_image(*p, backdrop=False)}" alt="">' for p in pets)
    st.html('<div class="rp-hero"><header><img src="app/static/logo.svg" alt="">RescuePaw AI</header>'
            "<h2>Rescue.<br>Treat.<br>Rehome.</h2><p>Report an animal, find it a doctor, or meet one that needs a home.</p>"
            f'<div class="row">{row}</div><div class="tape"></div></div>')
