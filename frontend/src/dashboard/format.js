export const number = value => Number(value || 0).toLocaleString(undefined, { maximumFractionDigits: 2 })
export const money = (value, currency) => `${currency || ''} ${Number(value || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`.trim()
export function valueText(panel, currency) {
  return panel.unit === 'money' ? money(panel.value, currency) : panel.unit === 'count' ? number(panel.value) : panel.value
}
export function cellText(key, value, currency, row = {}) {
  if (value === undefined || value === null || value === '') return 'Not recorded'
  if (['amount', 'selling_rate', 'tax_inclusive', 'debit', 'credit', 'valuation_rate', 'cost', 'profit'].includes(key)) return money(value, row.currency || currency)
  return typeof value === 'number' ? number(value) : String(value)
}
