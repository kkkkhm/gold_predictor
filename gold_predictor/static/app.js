const state = {
  payload: null,
  loading: false,
  secondsUntilRefresh: 60,
  refreshIntervalSeconds: 300,
  selectedRange: "realtime",
  selectedUnit: "domestic",
  chartMeta: {},
};

const $ = (id) => document.getElementById(id);

function fmt(value, digits = 2) {
  return value === null || value === undefined || Number.isNaN(Number(value))
    ? "--"
    : Number(value).toFixed(digits);
}

function pct(value) {
  return value === null || value === undefined ? "--" : `${Number(value).toFixed(2)}%`;
}

function refreshLabel(seconds) {
  if (seconds >= 60) {
    const minutes = Math.round(seconds / 60);
    return `每 ${minutes} 分钟更新`;
  }
  return `每 ${seconds} 秒更新`;
}

async function loadPrediction() {
  if (state.loading) return;
  state.loading = true;
  const button = $("refreshButton");
  button.disabled = true;
  button.textContent = "刷新中";
  try {
    const response = await fetch("/api/prediction", { cache: "no-store" });
    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }
    state.payload = await response.json();
    state.refreshIntervalSeconds = state.payload.refresh_interval_seconds || 300;
    state.secondsUntilRefresh = state.refreshIntervalSeconds;
    render(state.payload);
  } catch (error) {
    $("trend").textContent = "加载失败";
    $("dataMode").textContent = String(error);
  } finally {
    button.disabled = false;
    button.textContent = "刷新预测";
    state.loading = false;
  }
}

function render(data) {
  const prediction = data.prediction;
  const market = data.market;
  const macro = market.macro;
  const technical = data.technical;
  const sentiment = data.sentiment;
  const trendClass = prediction.trend === "上涨" ? "up" : prediction.trend === "下跌" ? "down" : "flat";

  $("trend").textContent = prediction.trend;
  $("trend").className = trendClass;
  $("score").textContent = `综合评分 ${fmt(prediction.score, 3)}`;
  $("goldPrice").textContent = fmt(market.gold_price);
  $("goldChange").textContent = `美元/盎司，5 日变动 ${pct(market.gold_5d_change_pct)}`;
  $("goldCny").textContent = `${fmt(market.gold_price_cny_per_gram)} 元/克`;
  $("usdCny").textContent = `USD/CNY ${fmt(market.usd_cny, 4)}`;
  $("chartFx").textContent = `USD/CNY ${fmt(market.usd_cny, 4)}`;
  $("confidence").textContent = `${Math.round(prediction.confidence * 100)}%`;
  $("generatedAt").textContent = data.generated_at;
  const cacheText = data.cache_status === "stale-refreshing" ? "后台刷新中" : "最新缓存";
  $("dataMode").textContent = `${market.source_notes.length || macro.data_notes.length ? "含备用数据" : "实时数据"} / ${cacheText}`;
  $("nextRefresh").textContent = `${refreshLabel(state.refreshIntervalSeconds)}，${state.secondsUntilRefresh} 秒后刷新`;

  $("technicalSummary").textContent = technical.summary;
  $("maShort").textContent = fmt(technical.ma_short);
  $("maLong").textContent = fmt(technical.ma_long);
  $("rsi").textContent = fmt(technical.rsi);
  $("macd").textContent = `${fmt(technical.macd)} / ${fmt(technical.macd_signal)}`;

  $("dollarIndex").textContent = `${fmt(macro.dollar_index)} (${pct(macro.dollar_5d_change_pct)})`;
  $("treasury").textContent = `${fmt(macro.treasury_10y)} (${pct(macro.treasury_5d_change_pct)})`;
  $("oil").textContent = `${fmt(macro.crude_oil)} (${pct(macro.crude_5d_change_pct)})`;
  $("cpi").textContent = pct(macro.cpi_yoy_pct);

  $("sentimentLabel").textContent = sentiment.label;
  $("sentimentScore").textContent = fmt(prediction.sentiment_score, 3);
  $("safeHaven").textContent = fmt(prediction.safe_haven_score, 3);
  $("newsCounts").textContent = `${sentiment.positive_count} / ${sentiment.negative_count} / ${sentiment.neutral_count}`;
  renderFactorScores(prediction.factor_scores || {});

  renderList("reasons", prediction.reasons);
  renderList("risks", prediction.risks);
  renderNews(data.news_items);
  drawSelectedChart();
  drawConfidenceChart(data.projection || [], data.market.usd_cny, state.selectedUnit);
}

function renderFactorScores(scores) {
  const labels = {
    technical: "技术",
    macro: "宏观",
    news: "新闻",
    cross_asset: "跨资产",
    risk_regime: "风险环境",
    safe_haven: "避险",
  };
  const list = $("factorScores");
  list.innerHTML = "";
  Object.entries(labels).forEach(([key, label]) => {
    const row = document.createElement("div");
    const dt = document.createElement("dt");
    const dd = document.createElement("dd");
    dt.textContent = label;
    dd.textContent = fmt(scores[key], 3);
    row.appendChild(dt);
    row.appendChild(dd);
    list.appendChild(row);
  });
}

function renderList(id, items) {
  const element = $(id);
  element.innerHTML = "";
  items.forEach((item) => {
    const li = document.createElement("li");
    li.textContent = item;
    element.appendChild(li);
  });
}

function renderNews(items) {
  const list = $("newsList");
  list.innerHTML = "";
  items.slice(0, 10).forEach((item) => {
    const row = document.createElement("div");
    row.className = "news-item";
    const link = document.createElement("a");
    link.href = item.link;
    link.textContent = item.title;
    link.target = "_blank";
    link.rel = "noreferrer";
    const meta = document.createElement("p");
    meta.textContent = `${item.source} / ${item.keyword}`;
    row.appendChild(link);
    row.appendChild(meta);
    list.appendChild(row);
  });
}

function drawSelectedChart() {
  if (!state.payload) return;
  const ranges = state.payload.history_ranges || {};
  const selected = ranges[state.selectedRange] || ranges.realtime;
  if (!selected) return;
  const usdCny = state.payload.market.usd_cny;
  const history = normalizeHistoryForChart(selected.points, usdCny, state.selectedUnit);
  const projection = normalizeProjectionForChart(state.payload.projection, usdCny, state.selectedUnit);
  const technical = state.payload.technical || {};
  const levels = {
    support: toDisplayPrice(technical.support_60d || technical.support, usdCny, state.selectedUnit),
    resistance: toDisplayPrice(technical.resistance_60d || technical.resistance, usdCny, state.selectedUnit),
  };
  drawChart(history, projection, selected, levels);
  drawConfidenceChart(state.payload.projection || [], usdCny, state.selectedUnit);
}

function normalizeHistoryForChart(points, usdCny, unit) {
  return (points || []).map((point) => ({
    date: point.date,
    value: toDisplayPrice(point.close, usdCny, unit),
  })).filter((point) => Number.isFinite(point.value));
}

function normalizeProjectionForChart(points, usdCny, unit) {
  return (points || []).map((point) => {
    const expected = unit === "domestic" && point.expected_cny_per_gram
      ? point.expected_cny_per_gram
      : toDisplayPrice(point.p50 ?? point.expected, usdCny, unit);
    const upper = unit === "domestic" && point.upper_cny_per_gram
      ? point.upper_cny_per_gram
      : toDisplayPrice(point.p75 ?? point.upper, usdCny, unit);
    const lower = unit === "domestic" && point.lower_cny_per_gram
      ? point.lower_cny_per_gram
      : toDisplayPrice(point.p25 ?? point.lower, usdCny, unit);
    return {
      date: point.date,
      expected,
      upper,
      lower,
    };
  }).filter((point) => Number.isFinite(point.expected) && Number.isFinite(point.upper) && Number.isFinite(point.lower));
}

function toDisplayPrice(usdPerOunce, usdCny, unit) {
  if (usdPerOunce === null || usdPerOunce === undefined || Number.isNaN(Number(usdPerOunce))) {
    return null;
  }
  if (unit === "domestic" && usdCny) {
    return usdPerOunce * usdCny / 31.1034768;
  }
  return usdPerOunce;
}

function drawChart(history, projection, rangeMeta, levels) {
  const canvas = $("priceChart");
  const ctx = canvas.getContext("2d");
  const width = canvas.width;
  const height = canvas.height;
  ctx.clearRect(0, 0, width, height);

  const allValues = [
    ...history.map((point) => point.value),
    ...projection.map((point) => point.upper),
    ...projection.map((point) => point.lower),
  ].filter((value) => Number.isFinite(value));
  if (!allValues.length) {
    drawEmptyChart(ctx, width, height, "暂无可用历史数据");
    state.chartMeta.priceChart = { canvas, points: [] };
    return;
  }
  const min = Math.min(...allValues);
  const max = Math.max(...allValues);
  const pad = Math.max(8, (max - min) * 0.12);
  const yMin = min - pad;
  const yMax = max + pad;
  const left = 58;
  const right = 24;
  const top = 24;
  const bottom = 46;
  const chartWidth = width - left - right;
  const chartHeight = height - top - bottom;
  const sampledHistory = sampleSeries(history, 500);
  const sampledProjection = projection;
  const hasHistory = sampledHistory.length > 0;
  const totalPoints = Math.max(1, sampledHistory.length + sampledProjection.length - (hasHistory && sampledProjection.length ? 1 : 0));

  const xAt = (index) => left + (index / Math.max(1, totalPoints - 1)) * chartWidth;
  const yAt = (value) => top + ((yMax - value) / (yMax - yMin)) * chartHeight;
  const projectionOffset = hasHistory ? sampledHistory.length - 1 : 0;

  drawGrid(ctx, left, top, chartWidth, chartHeight, yMin, yMax);
  drawBand(ctx, sampledProjection, projectionOffset, xAt, yAt);
  drawLine(ctx, sampledHistory.map((point, index) => ({ x: xAt(index), y: yAt(point.value) })), "#d9a679", 3, false);
  drawLine(
    ctx,
    sampledProjection.map((point, index) => ({ x: xAt(projectionOffset + index), y: yAt(point.expected) })),
    "#36679b",
    3,
    true
  );
  drawExtrema(ctx, sampledHistory, xAt, yAt);
  if (hasHistory) {
    drawSeparator(ctx, xAt(sampledHistory.length - 1), top, chartHeight);
  }
  drawLabels(ctx, history, projection, rangeMeta, left, top, chartWidth, chartHeight);
  state.chartMeta.priceChart = {
    canvas,
    points: [
      ...sampledHistory.map((point, index) => ({
        type: "history",
        x: xAt(index),
        y: yAt(point.value),
        date: point.date,
        value: point.value,
      })),
      ...sampledProjection.map((point, index) => ({
        type: "projection",
        x: xAt(projectionOffset + index),
        y: yAt(point.expected),
        date: point.date,
        expected: point.expected,
        lower: point.lower,
        upper: point.upper,
      })),
    ],
  };
}

function drawEmptyChart(ctx, width, height, message) {
  ctx.clearRect(0, 0, width, height);
  ctx.fillStyle = "#667085";
  ctx.font = "18px Segoe UI, Arial";
  ctx.textAlign = "center";
  ctx.fillText(message, width / 2, height / 2);
  ctx.textAlign = "left";
}

function drawSupportResistance(ctx, levels, yAt, left, top, chartWidth, chartHeight, yMin, yMax) {
  [
    { label: "支撑", value: levels.support, color: "#17855b" },
    { label: "压力", value: levels.resistance, color: "#b94747" },
  ].forEach((level) => {
    if (level.value === null || level.value === undefined || level.value < yMin || level.value > yMax) return;
    const y = yAt(level.value);
    ctx.save();
    ctx.strokeStyle = level.color;
    ctx.lineWidth = 1.5;
    ctx.setLineDash([6, 6]);
    ctx.beginPath();
    ctx.moveTo(left, y);
    ctx.lineTo(left + chartWidth, y);
    ctx.stroke();
    ctx.fillStyle = level.color;
    ctx.font = "13px Segoe UI, Arial";
    ctx.fillText(`${level.label} ${level.value.toFixed(2)}`, left + chartWidth - 112, Math.max(top + 14, Math.min(top + chartHeight - 6, y - 6)));
    ctx.restore();
  });
}

function drawConfidenceChart(projection, usdCny, unit) {
  const canvas = $("confidenceChart");
  if (!canvas || !projection.length) return;
  const ctx = canvas.getContext("2d");
  const width = canvas.width;
  const height = canvas.height;
  ctx.clearRect(0, 0, width, height);

  const left = 58;
  const right = 74;
  const top = 20;
  const bottom = 40;
  const chartWidth = width - left - right;
  const chartHeight = height - top - bottom;
  const confidenceValues = projection.map((point) => Number(point.confidence || 0));
  const priceProjection = normalizeProjectionForChart(projection, usdCny, unit);
  const priceSeries = priceProjection.map((point) => point.expected);
  const lowerSeries = priceProjection.map((point) => point.lower);
  const upperSeries = priceProjection.map((point) => point.upper);
  const min = Math.max(0, Math.min(...confidenceValues) - 0.05);
  const max = Math.min(1, Math.max(...confidenceValues) + 0.05);
  const yMin = Math.min(min, 0.5);
  const yMax = Math.max(max, 0.9);
  const priceMinRaw = Math.min(...lowerSeries);
  const priceMaxRaw = Math.max(...upperSeries);
  const pricePad = Math.max(unit === "domestic" ? 2 : 8, (priceMaxRaw - priceMinRaw) * 0.18);
  const priceMin = priceMinRaw - pricePad;
  const priceMax = priceMaxRaw + pricePad;
  const xAt = (index) => left + (index / (projection.length - 1)) * chartWidth;
  const yAt = (value) => top + ((yMax - value) / (yMax - yMin)) * chartHeight;
  const priceYAt = (value) => top + ((priceMax - value) / (priceMax - priceMin)) * chartHeight;

  drawConfidenceGrid(ctx, left, top, chartWidth, chartHeight, yMin, yMax, priceMin, priceMax);
  drawConfidencePriceBand(ctx, priceProjection, xAt, priceYAt);
  const pricePoints = priceSeries.map((value, index) => ({
    x: xAt(index),
    y: priceYAt(value),
  }));
  const points = projection.map((point, index) => ({
    x: xAt(index),
    y: yAt(Number(point.confidence || 0)),
  }));
  drawLine(ctx, pricePoints, "#36679b", 3, true);
  drawLine(ctx, points, "#17855b", 3, false);
  points.forEach((point, index) => {
    if (index % 2 === 0 || index === points.length - 1) {
      ctx.fillStyle = "#17855b";
      ctx.beginPath();
      ctx.arc(point.x, point.y, 4, 0, Math.PI * 2);
      ctx.fill();
    }
  });
  ctx.fillStyle = "#18202a";
  ctx.font = "13px Segoe UI, Arial";
  const unitLabel = unit === "domestic" ? "元/克" : "美元/盎司";
  ctx.fillText("每日预测置信度", left + 8, top + 18);
  ctx.fillStyle = "#36679b";
  ctx.fillText(`预测金价（${unitLabel}）`, left + chartWidth - 118, top + 18);
  ctx.fillStyle = "#667085";
  ctx.font = "18px Segoe UI, Arial";
  ctx.fillText(formatAxisDate(projection[0].date, "1d"), left, top + chartHeight + 28);
  ctx.fillText(formatAxisDate(projection[projection.length - 1].date, "1d"), left + chartWidth - 58, top + chartHeight + 28);
  state.chartMeta.confidenceChart = {
    canvas,
    points: projection.map((point, index) => ({
      x: xAt(index),
      y: yAt(Number(point.confidence || 0)),
      date: point.date,
      confidence: Number(point.confidence || 0),
      expected: priceProjection[index].expected,
      lower: priceProjection[index].lower,
      upper: priceProjection[index].upper,
    })),
  };
}

function drawConfidencePriceBand(ctx, priceProjection, xAt, priceYAt) {
  if (!priceProjection.length) return;
  ctx.beginPath();
  priceProjection.forEach((point, index) => {
    const x = xAt(index);
    const y = priceYAt(point.upper);
    index === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
  });
  [...priceProjection].reverse().forEach((point, reverseIndex) => {
    const index = priceProjection.length - 1 - reverseIndex;
    ctx.lineTo(xAt(index), priceYAt(point.lower));
  });
  ctx.closePath();
  ctx.fillStyle = "rgba(54, 103, 155, 0.13)";
  ctx.fill();
}

function drawConfidenceGrid(ctx, left, top, chartWidth, chartHeight, yMin, yMax, priceMin, priceMax) {
  ctx.strokeStyle = "#e8dfd1";
  ctx.lineWidth = 1;
  ctx.fillStyle = "#667085";
  ctx.font = "13px Segoe UI, Arial";
  for (let i = 0; i <= 3; i += 1) {
    const y = top + (chartHeight / 3) * i;
    ctx.beginPath();
    ctx.moveTo(left, y);
    ctx.lineTo(left + chartWidth, y);
    ctx.stroke();
    const value = yMax - ((yMax - yMin) / 3) * i;
    ctx.fillText(`${Math.round(value * 100)}%`, 12, y + 4);
    const priceValue = priceMax - ((priceMax - priceMin) / 3) * i;
    ctx.fillStyle = "#36679b";
    ctx.fillText(priceValue.toFixed(0), left + chartWidth + 10, y + 4);
    ctx.fillStyle = "#667085";
  }
}

function sampleSeries(items, maxPoints) {
  if (items.length <= maxPoints) return items;
  const sampled = [];
  const stride = (items.length - 1) / (maxPoints - 1);
  for (let index = 0; index < maxPoints; index += 1) {
    sampled.push(items[Math.round(index * stride)]);
  }
  return sampled;
}

function drawGrid(ctx, left, top, chartWidth, chartHeight, yMin, yMax) {
  ctx.strokeStyle = "#e8dfd1";
  ctx.lineWidth = 1;
  ctx.fillStyle = "#667085";
  ctx.font = "13px Segoe UI, Arial";
  for (let i = 0; i <= 4; i += 1) {
    const y = top + (chartHeight / 4) * i;
    ctx.beginPath();
    ctx.moveTo(left, y);
    ctx.lineTo(left + chartWidth, y);
    ctx.stroke();
    const value = yMax - ((yMax - yMin) / 4) * i;
    ctx.fillText(value.toFixed(0), 10, y + 4);
  }
}

function drawExtrema(ctx, history, xAt, yAt) {
  if (!history.length) return;
  let highIndex = 0;
  let lowIndex = 0;
  history.forEach((point, index) => {
    if (point.value > history[highIndex].value) highIndex = index;
    if (point.value < history[lowIndex].value) lowIndex = index;
  });
  [
    { index: highIndex, value: history[highIndex].value },
    { index: lowIndex, value: history[lowIndex].value },
  ].forEach((mark) => {
    const x = xAt(mark.index);
    const y = yAt(mark.value);
    ctx.strokeStyle = "#aaa7a2";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(Math.min(x + 72, 1040), y);
    ctx.stroke();
    ctx.fillStyle = "#9d9d9d";
    ctx.font = "20px Segoe UI, Arial";
    ctx.fillText(mark.value.toFixed(2), Math.min(x + 82, 1010), y + 7);
  });
}

function drawSeparator(ctx, x, top, chartHeight) {
  ctx.save();
  ctx.strokeStyle = "#d7bd88";
  ctx.lineWidth = 2;
  ctx.setLineDash([2, 4]);
  ctx.beginPath();
  ctx.moveTo(x, top);
  ctx.lineTo(x, top + chartHeight);
  ctx.stroke();
  ctx.restore();
}

function drawBand(ctx, projection, offset, xAt, yAt) {
  if (!projection.length) return;
  ctx.beginPath();
  projection.forEach((point, index) => {
    const x = xAt(offset + index);
    const y = yAt(point.upper);
    index === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
  });
  [...projection].reverse().forEach((point, reverseIndex) => {
    const index = projection.length - 1 - reverseIndex;
    ctx.lineTo(xAt(offset + index), yAt(point.lower));
  });
  ctx.closePath();
  ctx.fillStyle = "rgba(54, 103, 155, 0.14)";
  ctx.fill();
}

function drawLine(ctx, points, color, width, dashed) {
  if (!points.length) return;
  ctx.save();
  ctx.strokeStyle = color;
  ctx.lineWidth = width;
  ctx.setLineDash(dashed ? [8, 7] : []);
  ctx.beginPath();
  points.forEach((point, index) => {
    index === 0 ? ctx.moveTo(point.x, point.y) : ctx.lineTo(point.x, point.y);
  });
  ctx.stroke();
  ctx.restore();
}

function drawLabels(ctx, history, projection, rangeMeta, left, top, chartWidth, chartHeight) {
  ctx.fillStyle = "#18202a";
  ctx.font = "13px Segoe UI, Arial";
  const unitLabel = state.selectedUnit === "domestic" ? "国内金价（元/克）" : "国际金价（美元/盎司）";
  ctx.fillText(`${rangeMeta.label}${unitLabel}（${rangeMeta.step}）`, left + 8, top + 18);
  ctx.fillStyle = "#36679b";
  ctx.fillText("未来两周预测带（P25/P50/P75）", left + chartWidth - 202, top + 18);
  ctx.fillStyle = "#667085";
  if (history.length) {
    ctx.font = "20px Segoe UI, Arial";
    ctx.fillText(formatAxisDate(history[0].date, rangeMeta.step), left, top + chartHeight + 30);
    ctx.fillText(formatAxisDate(history[history.length - 1].date, rangeMeta.step), left + chartWidth * 0.56, top + chartHeight + 30);
  }
  if (projection.length) {
    ctx.fillText(formatAxisDate(projection[projection.length - 1].date, "1d"), left + chartWidth - 58, top + chartHeight + 30);
  }
}

function formatAxisDate(date, step) {
  if (!date) return "";
  if (step === "1m") {
    const parts = date.split("T");
    return parts[1] ? parts[1].slice(0, 5) : date.slice(11, 16);
  }
  return date.slice(5);
}

function canvasPoint(event, canvas) {
  const rect = canvas.getBoundingClientRect();
  return {
    x: (event.clientX - rect.left) * (canvas.width / rect.width),
    y: (event.clientY - rect.top) * (canvas.height / rect.height),
  };
}

function nearestPoint(points, x) {
  if (!points || !points.length) return null;
  return points.reduce((best, point) => (
    Math.abs(point.x - x) < Math.abs(best.x - x) ? point : best
  ), points[0]);
}

function showTooltip(event, html) {
  const tooltip = $("chartTooltip");
  tooltip.innerHTML = html;
  tooltip.hidden = false;
  const margin = 14;
  const width = tooltip.offsetWidth || 240;
  const height = tooltip.offsetHeight || 120;
  let left = event.clientX + margin;
  let top = event.clientY + margin;
  if (left + width > window.innerWidth - 8) left = event.clientX - width - margin;
  if (top + height > window.innerHeight - 8) top = event.clientY - height - margin;
  tooltip.style.left = `${Math.max(8, left)}px`;
  tooltip.style.top = `${Math.max(8, top)}px`;
}

function hideTooltip() {
  const tooltip = $("chartTooltip");
  if (tooltip) tooltip.hidden = true;
}

function setupChartHover() {
  const priceCanvas = $("priceChart");
  const confidenceCanvas = $("confidenceChart");
  if (priceCanvas) {
    priceCanvas.addEventListener("mousemove", (event) => {
      const meta = state.chartMeta.priceChart;
      if (!meta) return;
      const point = canvasPoint(event, priceCanvas);
      const nearest = nearestPoint(meta.points, point.x);
      if (!nearest) return;
      if (nearest.type === "history") {
        showTooltip(event, `<strong>${nearest.date}</strong>历史金价：${fmt(nearest.value)}`);
      } else {
        showTooltip(event, `<strong>${nearest.date}</strong>预测中位数：${fmt(nearest.expected)}<br>预测区间：${fmt(nearest.lower)} - ${fmt(nearest.upper)}`);
      }
    });
    priceCanvas.addEventListener("mouseleave", hideTooltip);
  }
  if (confidenceCanvas) {
    confidenceCanvas.addEventListener("mousemove", (event) => {
      const meta = state.chartMeta.confidenceChart;
      if (!meta) return;
      const point = canvasPoint(event, confidenceCanvas);
      const nearest = nearestPoint(meta.points, point.x);
      if (!nearest) return;
      showTooltip(
        event,
        `<strong>${nearest.date}</strong>置信度：${Math.round(nearest.confidence * 100)}%<br>预测金价：${fmt(nearest.expected)}<br>预测区间：${fmt(nearest.lower)} - ${fmt(nearest.upper)}`
      );
    });
    confidenceCanvas.addEventListener("mouseleave", hideTooltip);
  }
}

$("refreshButton").addEventListener("click", loadPrediction);
document.querySelectorAll(".range-tab").forEach((button) => {
  button.addEventListener("click", () => {
    state.selectedRange = button.dataset.range;
    document.querySelectorAll(".range-tab").forEach((tab) => tab.classList.toggle("active", tab === button));
    drawSelectedChart();
  });
});
document.querySelectorAll(".unit-tab").forEach((button) => {
  button.addEventListener("click", () => {
    state.selectedUnit = button.dataset.unit;
    document.querySelectorAll(".unit-tab").forEach((tab) => tab.classList.toggle("active", tab === button));
    drawSelectedChart();
  });
});
setupChartHover();
loadPrediction();

setInterval(() => {
  if (state.loading) return;
  state.secondsUntilRefresh -= 1;
  if ($("nextRefresh")) {
    $("nextRefresh").textContent = `${refreshLabel(state.refreshIntervalSeconds)}，${Math.max(state.secondsUntilRefresh, 0)} 秒后刷新`;
  }
  if (state.secondsUntilRefresh <= 0) {
    loadPrediction();
  }
}, 1000);
