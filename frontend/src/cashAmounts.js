// Values are in the currency being entered, after conversion from the sale.
export const lkrDenominations = [5000, 2000, 1000, 500, 200, 100, 50, 20, 10, 5, 2, 1]

export function cashSuggestions(due, currency) {
  if (!Number.isFinite(due) || due <= 0) return []
  const cents = Math.round((due + Number.EPSILON) * 100)
  const steps = currency === 'LKR' ? [10, 50, 100, 500, 1000, 2000, 5000] : [5, 10, 50]
  const values = [cents, ...steps.map(step => {
    const units = cents / (step * 100)
    const multiple = currency === 'LKR' && step >= 500 ? Math.floor(units) + 1 : Math.ceil(units)
    return multiple * step * 100
  })]
  return [...new Set(values)].slice(0, currency === 'LKR' ? 6 : 4).map(value => value / 100)
}
