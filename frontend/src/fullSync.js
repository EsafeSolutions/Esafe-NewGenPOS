// A manual sync uses the same idempotent upload queue as automatic reconnect.
// Refresh only this user/outlet, and never report a partial cache as complete.
export async function runFullSync({ session, catalog, ping, prepareOffline = async () => {}, onStage = () => {} }) {
  const user = session.user, profile = session.posProfile
  const checkScope = () => {
    if (user !== session.user || profile !== session.posProfile) {
      throw new Error('The user or outlet changed. Run Send & sync again.')
    }
  }
  onStage('Checking connection…')
  const status = await ping()
  checkScope()
  if (!status?.ok || status.user !== user) throw new Error('Sign in again before sending saved sales.')
  session.offline = false
  onStage('Sending queued sales and returns…')
  await session.flushQueue()
  if (session.syncing) throw new Error('Another upload is running. Wait for it to finish, then sync again.')
  checkScope()
  onStage('Refreshing settings and promotions…')
  await session.refreshForSync()
  checkScope()
  onStage('Saving products, prices and stock…')
  if (!await catalog.cacheFullCatalog({ strict: true })) throw new Error('The product cache was not refreshed. Try again.')
  checkScope()
  onStage('Saving recent customers…')
  if (!await catalog.cacheCustomers({ strict: true })) throw new Error('The customer cache was not refreshed. Try again.')
  checkScope()
  await catalog.fetch(false, { strict: true })
  if (session.offline) throw new Error('Connection was lost. Saved work remains queued.')
  checkScope()
  onStage('Preparing offline app files…')
  await prepareOffline()
  checkScope()
  await session.refreshQueueCount()
  return { remaining: session.queuedCount, refused: session.refusedCount || 0 }
}
