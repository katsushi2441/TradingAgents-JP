const $ = (selector) => document.querySelector(selector);
const states = ["#emptyState", "#loadingState", "#errorState", "#results"];
const PUBLIC_PROXY = location.hostname === "tajp.exbridge.jp";
const PUBLIC_HISTORY_KEY = "tajp-analysis-history-v1";
const fmt = (value, digits = 1) => Number(value).toLocaleString("ja-JP", {
  minimumFractionDigits: digits,
  maximumFractionDigits: digits,
});
const escapeHtml = (value) => String(value)
  .replaceAll("&", "&amp;").replaceAll("<", "&lt;")
  .replaceAll(">", "&gt;").replaceAll('"', "&quot;");

function showState(selector) {
  states.forEach((item) => $(item).classList.toggle("hidden", item !== selector));
}

function errorDetail(body, fallback) {
  if (typeof body?.detail === "string") return body.detail;
  if (Array.isArray(body?.detail)) return body.detail.map((item) => item.msg).join(" / ");
  return fallback;
}

async function api(path, options = {}) {
  const target = PUBLIC_PROXY
    ? `/api.php?route=${encodeURIComponent(path)}`
    : path;
  const response = await fetch(target, options);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(errorDetail(body, `HTTP ${response.status}`));
  return body;
}

function pillClass(stance) {
  return stance === "強気" ? "強気" : stance === "弱気" ? "弱気" : "";
}

function listHtml(items, emptyText) {
  if (!items?.length) return `<li>${escapeHtml(emptyText)}</li>`;
  return items.map((item) => `<li>${escapeHtml(item)}</li>`).join("");
}

let currentRun = null;

function shareUrl(run) {
  return `${location.origin}${location.pathname}?r=${encodeURIComponent(run.id)}`;
}

function shareText(run) {
  const conf = Math.round(run.decision.confidence * 100);
  return `【AI投資委員会】${run.market.name}（${run.market.symbol}.T）の結論：${run.decision.action}（確信度${conf}%） #TradingAgentsJP #AI投資委員会`;
}

function wireShare() {
  const note = $("#shareNote");
  $("#shareX").addEventListener("click", () => {
    if (!currentRun) return;
    const u = new URL("https://twitter.com/intent/tweet");
    u.searchParams.set("text", shareText(currentRun));
    u.searchParams.set("url", shareUrl(currentRun));
    window.open(u.toString(), "_blank", "noopener");
  });
  $("#shareCopy").addEventListener("click", async () => {
    if (!currentRun) return;
    try {
      await navigator.clipboard.writeText(`${shareText(currentRun)}\n${shareUrl(currentRun)}`);
      note.textContent = "コピーしました";
    } catch {
      note.textContent = "コピーできませんでした";
    }
    setTimeout(() => { note.textContent = ""; }, 2500);
  });
}
wireShare();

function render(run) {
  currentRun = run;
  if (run.id) history.replaceState(null, "", `?r=${encodeURIComponent(run.id)}`);
  const { market, decision, debate } = run;
  $("#companyCode").textContent = `${market.symbol}.T · ${run.engine}`;
  $("#companyName").textContent = market.name;
  $("#dataSource").textContent = `${market.source} / ${new Date(market.as_of).toLocaleString("ja-JP")} 時点`;
  $("#price").textContent = `${fmt(market.price, 0)}円`;
  $("#dailyChange").textContent = `${market.change_1d_pct >= 0 ? "+" : ""}${fmt(market.change_1d_pct, 2)}%`;
  $("#dailyChange").className = market.change_1d_pct >= 0 ? "positive" : "negative";
  $("#action").textContent = decision.action;
  $("#summary").textContent = decision.summary;
  $("#confidence").textContent = `${Math.round(decision.confidence * 100)}%`;
  $("#momentum").textContent = `${market.momentum_20d_pct >= 0 ? "+" : ""}${fmt(market.momentum_20d_pct, 2)}%`;
  $("#rsi").textContent = fmt(market.rsi_14, 1);
  $("#volatility").textContent = `${fmt(market.volatility_20d_pct, 1)}%`;
  $("#allocation").textContent = `${fmt(decision.max_allocation_pct, 1)}%`;

  $("#analystGrid").innerHTML = run.analysts.map((item) => `
    <article class="agent-card">
      <header><h4>${escapeHtml(item.label)}</h4><span class="stance ${pillClass(item.stance)}">${escapeHtml(item.stance)}</span></header>
      <p>${escapeHtml(item.thesis)}</p>
      <small><span class="evidence-status">${escapeHtml(item.evidence_status)}</span> · 確信度 ${Math.round(item.confidence * 100)}%</small>
      ${item.evidence.length ? `<p>根拠：${escapeHtml(item.evidence.slice(0, 2).join(" / "))}</p>` : ""}
      ${item.risks.length ? `<p>注意：${escapeHtml(item.risks.slice(0, 2).join(" / "))}</p>` : ""}
    </article>`).join("");

  $("#bullCase").textContent = debate.bull_case;
  $("#bearCase").textContent = debate.bear_case;
  $("#unresolved").textContent = debate.unresolved.length
    ? `未解決：${debate.unresolved.join(" / ")}` : "主要な未解決事項はありません。";

  $("#riskGrid").innerHTML = run.risks.map((risk) => `
    <article class="risk-card">
      <header><h4>${risk.profile}</h4><span class="${risk.approved ? "approved" : "rejected"}">${risk.approved ? "承認" : "見送り"}</span></header>
      <strong>${fmt(risk.max_allocation_pct, 1)}%</strong>
      <small>最大配分</small>
      <p>${escapeHtml(risk.rationale)}</p>
    </article>`).join("");

  $("#conditions").innerHTML = listHtml(decision.conditions, "追加条件なし");
  $("#missingEvidence").innerHTML = listHtml(decision.missing_evidence, "不足資料なし");
  showState("#results");
  window.scrollTo({ top: $(".workspace").offsetTop - 12, behavior: "smooth" });
}

async function loadHistory() {
  try {
    if (PUBLIC_PROXY) {
      const runs = JSON.parse(localStorage.getItem(PUBLIC_HISTORY_KEY) || "[]");
      renderHistory(runs.map((run) => ({
        id: run.id,
        created_at: run.created_at,
        symbol: run.request.symbol,
        name: run.market.name,
        action: run.decision.action,
        confidence: run.decision.confidence,
        reference_price: run.decision.reference_price,
        run,
      })));
      return;
    }
    renderHistory(await api("/api/analyses"));
  } catch (error) {
    $("#history").innerHTML = `<p class="negative">${escapeHtml(error.message)}</p>`;
  }
}

function renderHistory(items) {
    if (!items.length) {
      $("#history").innerHTML = '<p class="muted">このブラウザの分析履歴はまだありません。</p>';
      return;
    }
    $("#history").innerHTML = items.map((item) => `
      <article class="history-item" data-id="${escapeHtml(item.id)}">
        <header><span>${escapeHtml(item.symbol)}.T</span><span>${new Date(item.created_at).toLocaleDateString("ja-JP")}</span></header>
        <strong>${escapeHtml(item.name)} · ${escapeHtml(item.action)}</strong>
        <small>${fmt(item.reference_price, 0)}円 / 確信度 ${Math.round(item.confidence * 100)}%</small>
      </article>`).join("");
    document.querySelectorAll(".history-item").forEach((node) => {
      node.addEventListener("click", async () => {
        try {
          const selected = items.find((item) => item.id === node.dataset.id);
          render(selected?.run || await api(`/api/analyses/${node.dataset.id}`));
        }
        catch (error) {
          $("#errorMessage").textContent = error.message;
          showState("#errorState");
        }
      });
    });
}

$("#analysisForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = $("#submitButton");
  button.disabled = true;
  showState("#loadingState");
  $("#loadingText").textContent = "市場データを取得し、各担当が独立評価しています…";
  const payload = {
    symbol: $("#symbol").value.trim(),
    risk_profile: $("#riskProfile").value,
    investment_horizon: $("#horizon").value,
    fundamentals_context: $("#fundamentals").value.trim(),
    news_context: $("#news").value.trim(),
  };
  try {
    const run = await api("/api/analyses", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    render(run);
    if (PUBLIC_PROXY) {
      const stored = JSON.parse(localStorage.getItem(PUBLIC_HISTORY_KEY) || "[]");
      localStorage.setItem(PUBLIC_HISTORY_KEY, JSON.stringify(
        [run, ...stored.filter((item) => item.id !== run.id)].slice(0, 10)
      ));
    }
    await loadHistory();
  } catch (error) {
    $("#errorMessage").textContent = error.message;
    showState("#errorState");
  } finally {
    button.disabled = false;
  }
});

(async () => {
  // 共有URL(?r=結果ID)で開かれたら、その分析結果を読み込んで表示する
  const sharedId = new URLSearchParams(location.search).get("r");
  if (sharedId && /^[A-Za-z0-9\-]{6,64}$/.test(sharedId)) {
    showState("#loadingState");
    $("#loadingText").textContent = "共有された分析結果を読み込んでいます…";
    try {
      render(await api(`/api/analyses/${sharedId}`));
    } catch (error) {
      $("#errorMessage").textContent = `共有された結果を読み込めませんでした（${error.message}）`;
      showState("#errorState");
    }
  }
  try {
    const health = await api("/api/health");
    $("#engineBadge").textContent = health.analysis_engine === "rules"
      ? "ルールMVP"
      : health.analysis_engine === "ksbrain" ? "ksbrain接続" : "AI接続";
  } catch {
    $("#engineBadge").textContent = "API停止";
  }
  await loadHistory();
})();
