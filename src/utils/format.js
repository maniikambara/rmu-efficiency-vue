export const BULAN = ['Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni', 'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember']

const isNil = (v) => v === null || v === undefined || Number.isNaN(Number(v))

// Angka dengan pemisah Indonesia (titik ribuan, koma desimal)
export function nf(v, d = 0) {
  if (isNil(v)) return '-'
  return Number(v).toLocaleString('id-ID', { minimumFractionDigits: d, maximumFractionDigits: d })
}

export const pc = (v, d = 1) => (isNil(v) ? '-' : `${nf(v * 100, d)}%`)

// Nilai satu faktor model dalam bentuk teks yang mudah dibaca
export function formatFactorValue(f, v) {
  if (isNil(v)) return 'tidak diketahui'
  if (f.kind === 'category') return f.categories[Math.round(v)] ?? 'tidak diketahui'
  if (f.kind === 'binary') return Number(v) === 1 ? 'Ya' : 'Tidak'
  if (f.kind === 'tech') return Number(v) < 0 ? 'Tidak ada' : `Ada, umur ${nf(v)} tahun`
  if (f.fmt === 'frac') return `${nf(v * 100)}%`
  if (f.fmt === 'pct') return `${nf(v, 1)}%`
  if (f.fmt === 'bulan') return BULAN[Math.round(v) - 1] ?? '-'
  if ((f.unit || '').includes('Rp')) return `Rp ${nf(v)} juta`
  return `${nf(v, f.fmt === 'int' ? 0 : 1)} ${f.unit || ''}`.trim()
}

// Unduh data sebagai CSV (UTF-8 dengan BOM agar terbaca benar di Excel)
export function downloadCsv(filename, columns, rows) {
  const esc = (v) => {
    const t = v === null || v === undefined ? '' : String(v)
    return /[",\n;]/.test(t) ? `"${t.replace(/"/g, '""')}"` : t
  }
  const lines = [columns.map((c) => esc(c.label)).join(',')]
  for (const r of rows) lines.push(columns.map((c) => esc(c.value ? c.value(r) : r[c.key])).join(','))
  const blob = new Blob(['\ufeff' + lines.join('\n')], { type: 'text/csv;charset=utf-8;' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  URL.revokeObjectURL(url)
}

export function histogram(values, binWidth, min, max) {
  const start = Math.floor(min / binWidth) * binWidth
  const n = Math.max(1, Math.ceil((max - start) / binWidth - 1e-9))
  const counts = Array(n).fill(0)
  for (const v of values) {
    const i = Math.min(n - 1, Math.max(0, Math.floor((v - start) / binWidth + 1e-9)))
    counts[i] += 1
  }
  return { start, counts, labels: counts.map((_, i) => nf(start + i * binWidth + binWidth / 2, 2)), edges: counts.map((_, i) => start + i * binWidth) }
}

export const short = (s, n = 34) => (s && s.length > n ? `${s.slice(0, n - 1)}\u2026` : s)
