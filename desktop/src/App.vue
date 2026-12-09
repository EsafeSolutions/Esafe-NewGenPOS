<template>
  <div class="desktop-app">
    <aside class="desktop-sidebar">
      <div class="desktop-logo">
        <Icon name="store" :size="30" />
        <div>EsafePOS<small>Windows workspace</small></div>
      </div>
      <nav aria-label="Desktop navigation">
        <button
          v-for="item in tabs"
          :key="item.id"
          :aria-current="tab === item.id ? 'page' : undefined"
          @click="tab = item.id"
        >
          <Icon :name="item.icon" :size="20" />{{ item.name }}
        </button>
      </nav>
      <div class="desktop-sidebar-foot">
        <Icon name="shield" :size="20" />
        <p>Same POS.<br />Same ERPNext records.</p>
      </div>
    </aside>

    <div class="desktop-content">
      <header class="desktop-topbar">
        <span>EsafePOS for Windows</span
        ><span class="desktop-version"
          >Desktop {{ info.version || '0.1.0' }}</span
        >
      </header>
      <main>
        <div v-if="!native" class="desktop-notice">
          <Icon name="monitor" />Browser preview. Connection management and
          launching the POS require the Windows application.
        </div>
        <div v-if="error" id="desktop-error" class="desktop-error" role="alert">
          <Icon name="warning" /><span>{{ error }}</span
          ><button aria-label="Dismiss error" @click="error = ''">
            <Icon name="close" />
          </button>
        </div>
        <p v-if="notice" class="desktop-success" role="status">{{ notice }}</p>

        <template v-if="tab === 'connection'">
          <div class="desktop-page-heading">
            <div>
              <h1>Your POS, connected.</h1>
              <p>
                Open your shop with the same features and ERPNext records you
                use on the web.
              </p>
            </div>
            <Icon name="monitor" :size="38" />
          </div>
          <div class="desktop-columns">
            <section
              class="desktop-panel connection-panel"
              aria-labelledby="connection-heading"
            >
              <div class="desktop-panel-heading">
                <h2 id="connection-heading">Connect to your shop</h2>
                <span class="desktop-tag">ERPNext + EsafePOS</span>
              </div>
              <label v-if="profiles.length" class="desktop-field"
                >Saved connection<select
                  :value="selected"
                  :disabled="Boolean(busy)"
                  @change="choose($event.target.value)"
                >
                  <option value="">Add a connection</option>
                  <option
                    v-for="profile in profiles"
                    :key="profile.id"
                    :value="profile.id"
                  >
                    {{ profile.name }}
                  </option>
                </select></label
              >
              <form
                :aria-busy="Boolean(busy)"
                :aria-describedby="error ? 'desktop-error' : undefined"
                @submit.prevent="save"
              >
                <label class="desktop-field"
                  >Connection name<input
                    v-model="form.name"
                    :disabled="Boolean(busy)"
                    maxlength="80"
                    placeholder="e.g. Main shop"
                    required
                    autocomplete="off"
                /></label>
                <label class="desktop-field"
                  >ERPNext site address<input
                    v-model="form.serverUrl"
                    :disabled="busy || Boolean(selected)"
                    type="url"
                    placeholder="https://your-shop.example.com"
                    required
                    autocomplete="url"
                    spellcheck="false"
                    aria-describedby="site-address-help"
                  /><small id="site-address-help"
                    >Use the site with EsafePOS installed. Paste the site
                    address or its /pos link.</small
                  ></label
                >
                <div class="desktop-actions">
                  <button
                    class="desktop-btn desktop-btn-primary"
                    :disabled="busy || !native"
                    type="submit"
                  >
                    <Icon name="check" />{{
                      busy === 'save'
                        ? 'Saving…'
                        : selected
                          ? 'Save name'
                          : 'Save connection'
                    }}</button
                  ><button
                    class="desktop-btn"
                    :disabled="busy || !native || !form.serverUrl"
                    type="button"
                    @click="check"
                  >
                    <Icon
                      name="refresh"
                      :class="{ spinning: busy === 'check' }"
                    />{{ busy === 'check' ? 'Checking…' : 'Test connection' }}
                  </button>
                </div>
              </form>
              <div v-if="checked" class="desktop-check" role="status">
                <Icon name="check" />
                <div>
                  <strong>EsafePOS assets found</strong>
                  <p>
                    {{ checked.latencyMs }} ms response. Sign in inside the POS
                    to verify your account and register access.
                  </p>
                </div>
              </div>
              <div class="desktop-launch">
                <div>
                  <h3>Ready to trade?</h3>
                  <p>
                    Sign in securely on your own ERPNext site. Your password
                    stays out of this setup screen.
                  </p>
                </div>
                <button
                  class="desktop-btn desktop-btn-primary desktop-open"
                  :disabled="busy || !selected || !native"
                  @click="open"
                >
                  <Icon name="store" :size="20" />{{
                    busy === 'open' ? 'Opening…' : 'Open POS'
                  }}<Icon name="chevron-right" /></button
                ><small
                  >You can open a saved connection during an outage. Offline
                  trading requires a previously prepared POS cache and the
                  existing offline permissions.</small
                >
              </div>
              <p v-if="selected" class="desktop-storage-note">
                <Icon name="shield" />Saved locally. This connection's site
                address is fixed to protect its offline data. Add a new
                connection to use another site.
              </p>
            </section>
            <section class="desktop-panel architecture-panel">
              <h2>One shop. Shared records.</h2>
              <ArchitectureDiagram /><button
                class="desktop-text-button"
                @click="tab = 'architecture'"
              >
                See how syncing works <Icon name="chevron-right" />
              </button>
            </section>
          </div>
          <div class="desktop-footnotes">
            <div>
              <Icon name="grid" /><span
                ><strong>Your full POS</strong>Sell, registers, stock, buying
                and reports stay in the existing interface.</span
              >
            </div>
            <div>
              <Icon name="exchange" /><span
                ><strong>One source of records</strong>Accepted transactions
                appear in ERPNext and the browser POS.</span
              >
            </div>
            <div>
              <Icon name="shield" /><span
                ><strong>Site-specific storage</strong>Each server has its own
                persistent Windows browser profile.</span
              >
            </div>
          </div>
        </template>

        <template v-else-if="tab === 'architecture'">
          <div class="desktop-page-heading">
            <div>
              <h1>How your Windows POS works</h1>
              <p>
                The desktop and browser connect to the same EsafePOS
                installation.
              </p>
            </div>
          </div>
          <div class="desktop-columns">
            <section class="desktop-panel"><ArchitectureDiagram /></section>
            <section class="desktop-panel desktop-explainer">
              <h2>From sale to shared records</h2>
              <ol>
                <li>
                  <strong>Open your saved shop</strong>
                  <p>
                    The Windows window loads /pos from your configured site.
                    ERPNext handles your sign-in and permissions.
                  </p>
                </li>
                <li>
                  <strong>Trade in your existing POS</strong>
                  <p>
                    Sales use the same EsafePOS APIs as the web app. No separate
                    copy of your accounting database is created.
                  </p>
                </li>
                <li>
                  <strong>Keep supported sales during an outage</strong>
                  <p>
                    The prepared POS cache and IndexedDB queue remain on this
                    device. Server-dependent features still need a connection.
                  </p>
                </li>
                <li>
                  <strong>Reconnect and reconcile</strong>
                  <p>
                    The existing queue retries with transaction identifiers to
                    prevent duplicate posting. Refused transactions stay visible
                    for review; other tills refresh from the server.
                  </p>
                </li>
              </ol>
              <div class="desktop-notice">
                A new installation needs an initial online sign-in and cache
                preparation. This connected edition does not provide a
                standalone ERPNext replacement.
              </div>
            </section>
          </div>
        </template>

        <template v-else>
          <div class="desktop-page-heading">
            <div>
              <h1>Keep your till up to date</h1>
              <p>
                The POS interface and the Windows application have separate
                update paths.
              </p>
            </div>
          </div>
          <div class="desktop-columns">
            <section class="desktop-panel">
              <Icon class="desktop-section-icon" name="globe" :size="30" />
              <h2>POS interface &amp; features</h2>
              <p>
                Your server supplies the POS. When an update is deployed, use
                the existing POS update prompt to review and accept it at a safe
                point.
              </p>
              <div class="desktop-detail-row">
                <span>Installed POS version</span
                ><strong>Shown inside your POS</strong>
              </div>
              <div class="desktop-detail-row">
                <span>Where to update</span
                ><strong>POS → Updates &amp; versions</strong>
              </div>
              <p class="desktop-muted">
                Updating the desktop launcher does not upgrade ERPNext or deploy
                server code.
              </p>
            </section>
            <section class="desktop-panel">
              <Icon class="desktop-section-icon" name="download" :size="30" />
              <h2>Windows application</h2>
              <p>
                Desktop {{ info.version || '0.1.0' }}. Updates are verified
                against the signing key included in this build.
              </p>
              <div v-if="!info.updaterConfigured" class="desktop-notice">
                An online desktop update service is not configured for this
                build. Install a newer trusted Windows installer to upgrade.
              </div>
              <template v-else
                ><button
                  class="desktop-btn"
                  :disabled="Boolean(busy)"
                  @click="checkUpdates"
                >
                  <Icon name="refresh" />{{
                    busy === 'updates'
                      ? 'Checking…'
                      : 'Check for desktop updates'
                  }}
                </button>
                <div v-if="update" class="desktop-update">
                  <h3>Version {{ update.version }}</h3>
                  <p class="desktop-release-notes">
                    {{ update.notes || 'A new desktop release is available.' }}
                  </p>
                  <label class="desktop-consent"
                    ><input v-model="updateConsent" type="checkbox" />I have
                    closed every POS and display window and am ready to
                    restart.</label
                  ><button
                    class="desktop-btn desktop-btn-primary"
                    :disabled="busy || !updateConsent"
                    @click="installUpdate"
                  >
                    {{
                      busy === 'install'
                        ? 'Downloading verified update…'
                        : 'Install and restart'
                    }}
                  </button>
                </div></template
              >
            </section>
          </div>
        </template>
      </main>
      <footer>
        EsafePOS desktop
        <span>Business records stay on your configured ERPNext site.</span>
      </footer>
    </div>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref, watch } from 'vue'
import Icon from '../../frontend/src/components/Icon.vue'
import ArchitectureDiagram from './ArchitectureDiagram.vue'
import { desktop, native } from './bridge'

const tabs = [
  { id: 'connection', name: 'Connection', icon: 'store' },
  { id: 'architecture', name: 'How it works', icon: 'exchange' },
  { id: 'updates', name: 'App updates', icon: 'download' },
]
const tab = ref('connection'),
  profiles = ref([]),
  selected = ref(''),
  busy = ref(''),
  error = ref(''),
  notice = ref(''),
  checked = ref(null)
const info = ref({}),
  update = ref(null),
  updateConsent = ref(false),
  form = reactive({ name: '', serverUrl: '' })

watch(
  () => form.serverUrl,
  () => {
    checked.value = null
  },
)
watch(tab, () => {
  notice.value = ''
  error.value = ''
})
function choose(id) {
  selected.value = id
  const profile = profiles.value.find((row) => row.id === id)
  form.name = profile?.name || ''
  form.serverUrl = profile?.serverUrl || ''
  checked.value = null
  notice.value = ''
  error.value = ''
}
async function run(operation, action) {
  if (busy.value) return
  busy.value = operation
  error.value = ''
  notice.value = ''
  try {
    await action()
  } catch (err) {
    error.value = String(err?.message || err)
  } finally {
    busy.value = ''
  }
}
function save() {
  return run('save', async () => {
    const profile = await desktop('save_connection', {
      id: selected.value || null,
      name: form.name,
      serverUrl: form.serverUrl,
    })
    profiles.value = await desktop('list_connections')
    choose(profile.id)
    notice.value = 'Connection saved on this device.'
  })
}
function check() {
  return run('check', async () => {
    checked.value = null
    checked.value = await desktop('test_connection', {
      serverUrl: form.serverUrl,
    })
  })
}
function open() {
  return run('open', async () => {
    await desktop('open_pos', { id: selected.value })
    notice.value =
      'Your POS window is open. Complete sign-in there if requested.'
  })
}
function checkUpdates() {
  return run('updates', async () => {
    update.value = null
    updateConsent.value = false
    const result = await desktop('check_desktop_update')
    update.value = result
    if (!result) notice.value = 'This desktop version is up to date.'
  })
}
function installUpdate() {
  return run('install', async () => {
    await desktop('install_desktop_update', {
      expectedVersion: update.value.version,
    })
  })
}
onMounted(() => {
  if (native)
    run('load', async () => {
      info.value = await desktop('desktop_info')
      profiles.value = await desktop('list_connections')
      if (profiles.value.length) choose(profiles.value[0].id)
    })
})
</script>
