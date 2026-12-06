export const FONT = 'Inter, system-ui, sans-serif'
export const COLORS = { teal: '#1D9E75', blue: '#378ADD', amber: '#BA7517', coral: '#D85A30', purple: '#9966CC', gray: '#888780', mid: '#B4B2A9' }

export function deepMerge(a, b) {
  if (Array.isArray(b) || b === null || typeof b !== 'object') return b
  const out = { ...(a && typeof a === 'object' && !Array.isArray(a) ? a : {}) }
  for (const k of Object.keys(b)) out[k] = deepMerge(out[k], b[k])
  return out
}

export function baseOptions(height = 300) {
  return {
    chart: {
      height,
      background: 'transparent',
      toolbar: { show: true, tools: { download: true, selection: false, zoom: false, zoomin: false, zoomout: false, pan: false, reset: false } },
      fontFamily: FONT,
      animations: { enabled: true, easing: 'easeinout', speed: 400 },
    },
    grid: { borderColor: 'rgba(128,128,128,0.1)', strokeDashArray: 3, xaxis: { lines: { show: false } }, yaxis: { lines: { show: true } } },
    tooltip: { style: { fontSize: '12px', fontFamily: FONT } },
    xaxis: { axisBorder: { show: false }, axisTicks: { show: false }, labels: { style: { colors: '#888780', fontSize: '11px' } } },
    yaxis: { labels: { maxWidth: 300, style: { colors: '#888780', fontSize: '11px' } } },
    legend: { position: 'top', horizontalAlign: 'left', fontSize: '12px', labels: { colors: '#5F5E5A' }, markers: { width: 10, height: 10, radius: 3 } },
    dataLabels: { enabled: false },
    stroke: { curve: 'smooth', width: 2.5 },
  }
}

export const opts = (height, extra) => deepMerge(baseOptions(height), extra)

export function donutOptions(labels, colors, formatter) {
  return {
    chart: { type: 'donut', background: 'transparent', fontFamily: FONT },
    colors,
    labels,
    dataLabels: { enabled: false },
    legend: { show: false },
    plotOptions: { pie: { donut: { size: '64%' } } },
    tooltip: formatter ? { y: { formatter } } : undefined,
    stroke: { width: 0 },
  }
}
