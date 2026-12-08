/* snow-fare-watch: página estática, lê data/summary.json e data/history.json */
(() => {
  "use strict";
  const MONTHS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
  const $ = (id) => document.getElementById(id);
  const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const fmtDate = (iso) => { const [y, m, d] = iso.split("-"); return `${d}/${m}/${y.slice(2)}`; };
  const fmtMonth = (ym) => `${MONTHS[+ym.slice(5) - 1]}/${ym.slice(2, 4)}`;
  let S, H, money, charts = {}, map, markers;

  // cor fixa por destino (ordem alfabética do IATA), nunca pela posição no ranking
  const colorOf = (iata) => {
    const codes = S.destinations.map((d) => d.iata).sort();
    const i = codes.indexOf(iata);
    return i >= 0 && i < 8 ? css(`--s${i + 1}`) : "#9c9c9c";
  };

  async function load() {
    try {
      const [s, h] = await Promise.all(["data/summary.json", "data/history.json"].map((u) =>
        fetch(u, { cache: "no-store" }).then((r) => { if (!r.ok) throw new Error(`${u}: HTTP ${r.status}`); return r.json(); })));
      S = s; H = h;
    } catch (e) {
      $("error").hidden = false;
      $("error").textContent = "Ainda não há dados publicados (" + e.message + ").";
      $("updated").textContent = "";
      return;
    }
    money = new Intl.NumberFormat("pt-BR", { style: "currency", currency: S.currency, maximumFractionDigits: 0 });
    $("origin").textContent = S.origin;
    const when = new Date(S.generated_at);
    $("updated").textContent = "· Atualizado em " + when.toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short", timeZone: "America/Sao_Paulo" }) + " (Brasília)";
    $("demo").hidden = S.mode !== "dry-run";
    fillFilters();
    $("f-country").addEventListener("change", render);
    $("f-month").addEventListener("change", render);
    $("footer").innerHTML = `Preços por pessoa, ida e volta, viagens de ${S.trip_length_days[0]} a ${S.trip_length_days[1]} dias, até ${S.max_stops} escala(s), ` +
      `janela ${fmtDate(S.travel_from)} a ${fmtDate(S.travel_to)}. Preço-alvo ${money.format(S.target_price)}. ` +
      `Fonte: ${esc(S.provider)}. Os preços vêm de buscas recentes e podem mudar na hora da compra. ` +
      `<a href="https://github.com/mlee-code/snow-fare-watch">Código no GitHub</a>.`;
    render();
  }

  function fillFilters() {
    const countries = new Map();
    const months = new Set();
    S.destinations.forEach((d) => { countries.set(d.country, d.country_name || d.country); Object.keys(d.by_month || {}).forEach((m) => months.add(m)); });
    [...countries].sort((a, b) => a[1].localeCompare(b[1])).forEach(([c, n]) => $("f-country").add(new Option(n, c)));
    [...months].sort().forEach((m) => $("f-month").add(new Option(fmtMonth(m), m)));
  }

  function view() {
    const country = $("f-country").value, month = $("f-month").value;
    return S.destinations
      .filter((d) => !country || d.country === country)
      .map((d) => ({ ...d, offer: month ? (d.by_month || {})[month] || null : d.current }))
      .sort((a, b) => (a.offer ? a.offer.price : Infinity) - (b.offer ? b.offer.price : Infinity));
  }

  function render() {
    const rows = view();
    renderHero(rows);
    renderTable(rows);
    renderFluct(rows);
    renderMonth(rows);
    renderEvol(rows);
    renderMap(rows);
    const n = rows.filter((r) => r.offer).length;
    $("f-info").textContent = `${n} de ${rows.length} destino(s) com preço`;
  }

  function renderHero(rows) {
    const b = rows.find((r) => r.offer);
    if (!b) { $("hero-price").textContent = "—"; $("hero-dest").textContent = "Nenhum preço para este filtro"; $("hero-meta").textContent = ""; $("hero-link").hidden = true; return; }
    const o = b.offer;
    $("hero-price").textContent = money.format(o.price);
    $("hero-dest").textContent = `${b.city} (${b.iata}) · ${b.country_name}`;
    $("hero-meta").textContent = `${b.region} · ${fmtDate(o.depart_date)} → ${fmtDate(o.return_date)} · ${o.airline || "?"} · ${o.stops} escala(s)`;
    $("hero-link").hidden = !o.link;
    if (o.link) $("hero-link").href = o.link;
  }

  function renderTable(rows) {
    const tb = document.querySelector("#ranking tbody");
    tb.innerHTML = rows.map((d, i) => {
      const o = d.offer;
      const t = d.trend_7d_pct;
      const trend = t == null || !o || $("f-month").value ? "—" : `<span class="${t > 0 ? "up" : t < 0 ? "down" : ""}">${t > 0 ? "▲" : t < 0 ? "▼" : ""} ${Math.abs(t).toFixed(1)}%</span>`;
      const tags = [];
      if (o && o.price <= S.target_price) tags.push('<span class="tag good">✓ abaixo do alvo</span>');
      if (o && !$("f-month").value && d.is_historic_low) tags.push('<span class="tag good">★ menor já visto</span>');
      return `<tr>
        <td>${o ? i + 1 : ""}</td>
        <td><span class="dot" style="background:${colorOf(d.iata)}"></span><span class="city">${esc(d.city)}</span> <span class="muted">${esc(d.iata)} · ${esc(d.country)}</span>
          <div class="region">${esc(d.region)}</div></td>
        <td class="num"><strong>${o ? money.format(o.price) : "—"}</strong>${tags.length ? "<br>" + tags.join("") : ""}</td>
        <td class="dates">${o ? `${fmtDate(o.depart_date)} →<br>${fmtDate(o.return_date)}` : '<span class="muted">sem oferta</span>'}</td>
        <td class="hide-sm">${o ? `${esc(o.airline || "?")} · ${o.stops}` : ""}</td>
        <td class="num hide-sm">${trend}</td>
        <td class="hide-sm" title="${esc(d.snow_note)}">${"❄".repeat(d.snow_score || 0)}</td>
        <td>${o && o.link ? `<a href="${esc(o.link)}" target="_blank" rel="noopener">ver</a>` : ""}</td>
      </tr>`;
    }).join("");
    $("rank-note").textContent = "❄ = nota da neve (1 a 5). Preços por pessoa, ida e volta.";
  }

  function baseOpts(extra = {}) {
    const ink2 = css("--ink2"), grid = css("--grid");
    return {
      responsive: true, maintainAspectRatio: false, animation: false,
      plugins: { legend: { display: false }, tooltip: { callbacks: {} } },
      scales: {
        x: { ticks: { color: ink2 }, grid: { color: grid }, border: { color: css("--base") } },
        y: { ticks: { color: ink2, callback: (v) => money.format(v) }, grid: { color: grid }, border: { display: false } },
      },
      ...extra,
    };
  }

  function draw(id, cfg) {
    if (charts[id]) charts[id].destroy();
    charts[id] = new Chart($(id), cfg);
  }

  function renderFluct(rows) {
    const list = rows.filter((d) => d.stats).sort((a, b) => a.stats.min - b.stats.min);
    const labels = list.map((d) => `${d.iata} · ${d.city}`);
    const opts = baseOpts({ indexAxis: "y" });
    opts.scales = { x: { ...opts.scales.y, beginAtZero: false, grace: "5%", ticks: { ...opts.scales.y.ticks, maxRotation: 0, autoSkipPadding: 12 }, grid: { color: css("--grid") } }, y: { ticks: { color: css("--ink2") }, grid: { display: false } } };
    opts.plugins.tooltip.callbacks.label = (c) => {
      const s = list[c.dataIndex].stats;
      return c.datasetIndex === 0 ? `mín ${money.format(s.min)} · máx ${money.format(s.max)}` : `média ${money.format(s.avg)} (${s.days} dias)`;
    };
    draw("c-fluct", {
      data: {
        labels,
        datasets: [
          { type: "bar", data: list.map((d) => [d.stats.min, d.stats.max]), backgroundColor: list.map((d) => colorOf(d.iata) + "66"), borderRadius: 4, borderSkipped: false, barThickness: 10 },
          { type: "scatter", data: list.map((d, i) => ({ x: d.stats.avg, y: labels[i] })), backgroundColor: list.map((d) => colorOf(d.iata)), borderColor: css("--surface"), borderWidth: 2, pointRadius: 6, pointHoverRadius: 8 },
        ],
      },
      options: opts,
    });
  }

  function renderMonth(rows) {
    const best = {};
    rows.forEach((d) => Object.entries(d.by_month || {}).forEach(([m, o]) => { if (!best[m] || o.price < best[m].price) best[m] = { ...o, city: d.city }; }));
    const months = Object.keys(best).sort();
    const minM = months.reduce((a, m) => (!a || best[m].price < best[a].price ? m : a), null);
    const opts = baseOpts();
    opts.scales.x.grid = { display: false };
    opts.plugins.tooltip.callbacks.label = (c) => { const o = best[months[c.dataIndex]]; return `${money.format(o.price)} · ${o.city} · ${fmtDate(o.depart_date)}`; };
    draw("c-month", {
      type: "bar",
      data: { labels: months.map(fmtMonth), datasets: [{ data: months.map((m) => best[m].price), backgroundColor: months.map((m) => (m === minM ? css("--s1") : css("--s1") + "88")), borderRadius: 4, maxBarThickness: 36 }] },
      options: opts,
    });
  }

  function renderEvol(rows) {
    const shown = rows.filter((d) => (H.series || {})[d.iata]);
    const opts = baseOpts({ interaction: { mode: "index", intersect: false } });
    opts.plugins.legend = { display: true, position: "bottom", labels: { color: css("--ink2"), boxWidth: 12, boxHeight: 2 } };
    opts.plugins.tooltip.itemSort = (a, b) => a.parsed.y - b.parsed.y;
    opts.plugins.tooltip.callbacks.label = (c) => `${c.dataset.label}: ${money.format(c.parsed.y)}`;
    opts.scales.x = { type: "category", ticks: { color: css("--ink2"), maxRotation: 0, autoSkipPadding: 16 }, grid: { display: false }, border: { color: css("--base") } };
    const days = [...new Set(shown.flatMap((d) => H.series[d.iata].map((p) => p[0])))].sort();
    const ds = shown.map((d) => {
      const map = Object.fromEntries(H.series[d.iata]);
      return { label: d.iata, data: days.map((x) => map[x] ?? null), borderColor: colorOf(d.iata), backgroundColor: colorOf(d.iata), borderWidth: 2, pointRadius: 0, pointHoverRadius: 4, spanGaps: true, tension: 0.2 };
    });
    ds.push({ label: "alvo", data: days.map(() => S.target_price), borderColor: css("--ink2"), borderDash: [5, 4], borderWidth: 1, pointRadius: 0, pointHoverRadius: 0 });
    draw("c-evol", { type: "line", data: { labels: days.map(fmtDate), datasets: ds }, options: opts });
  }

  function renderMap(rows) {
    if (typeof L === "undefined") { $("map").textContent = "Mapa indisponível (sem conexão com a biblioteca)."; return; }
    if (!map) {
      map = L.map("map", { scrollWheelZoom: false, worldCopyJump: true }).setView([-5, -70], 2);
      L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 8, attribution: "© OpenStreetMap" }).addTo(map);
      markers = L.layerGroup().addTo(map);
    }
    markers.clearLayers();
    const pts = [];
    rows.filter((d) => d.lat != null).forEach((d) => {
      const o = d.offer;
      const m = L.circleMarker([d.lat, d.lon], { radius: 8, color: "#fff", weight: 2, fillColor: colorOf(d.iata), fillOpacity: 1 });
      m.bindPopup(`<strong>${esc(d.city)} (${esc(d.iata)})</strong><br>${esc(d.region)}<br>${o ? money.format(o.price) + " · " + fmtDate(o.depart_date) : "sem oferta"}<br><small>${esc(d.snow_note)}</small>`);
      m.bindTooltip(`${d.iata} ${o ? money.format(o.price) : ""}`);
      m.addTo(markers);
      pts.push([d.lat, d.lon]);
    });
    if (pts.length) map.fitBounds(pts, { padding: [30, 30], maxZoom: 5 });
  }

  load();
})();
