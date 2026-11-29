import { t } from './i18n'

const legacy = {
  summary: 'sales_reports', products: 'sales_reports', profit: 'profit_report',
  customers: 'sales_reports', outlets: 'sales_reports', cashiers: 'cashier_report',
  dashboard: 'insights', salespeople: 'sales_by_person',
}

export function reportAllowed(permissions, report) {
  if (permissions?.insights_reports) return permissions.insights_reports[report] === true
  return Boolean(permissions?.[legacy[report]])
}

export function hasInsights(permissions) {
  return Object.keys(legacy).some(report => reportAllowed(permissions, report))
}

export async function authorizeReportExport(session, report) {
  try {
    if (session.offline || !await session.refreshReportAccess()) throw new Error(t('Could not verify report access. Connect and try again.'))
    if (!reportAllowed(session.permissions, report)) throw new Error(t('You do not have access to this report.'))
    return true
  } catch (error) {
    session.notify(error.message, true)
    return false
  }
}
