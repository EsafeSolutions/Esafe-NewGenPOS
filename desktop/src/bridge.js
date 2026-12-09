import { invoke, isTauri } from '@tauri-apps/api/core'

export const native = isTauri()

export function desktop(command, args = {}) {
  if (!native)
    throw new Error(
      'Open the installed Windows application to save a connection or launch a till. This browser shows the setup interface only.',
    )
  return invoke(command, args)
}
