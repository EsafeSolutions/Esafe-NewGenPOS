<template>
  <figure
    class="architecture"
    aria-label="Windows POS and ERPNext connection diagram"
  >
    <div class="diagram-clients">
      <div class="diagram-node diagram-primary">
        <Icon name="monitor" :size="24" /><strong>Windows POS</strong
        ><span>Your full EsafePOS interface</span>
      </div>
      <div class="diagram-node">
        <Icon name="globe" :size="24" /><strong>Browser POS</strong
        ><span>The same shop on the web</span>
      </div>
    </div>
    <div class="diagram-link">
      <span>HTTPS · your existing sign-in</span
      ><span aria-hidden="true">↓ ↑</span>
    </div>
    <div class="diagram-node diagram-server">
      <Icon name="exchange" :size="24" /><strong>EsafePOS + ERPNext</strong
      ><span>One API for sales, customers, stock and registers</span>
    </div>
    <div class="diagram-link diagram-short">
      <span aria-hidden="true">↓ ↑</span>
    </div>
    <div class="diagram-node">
      <Icon name="company" :size="24" /><strong>ERPNext database</strong
      ><span>Shared invoices, stock and accounting records</span>
    </div>
    <div class="diagram-local">
      <Icon name="shield" :size="20" />
      <div>
        <strong>Kept on this Windows device</strong>
        <p>
          SQLite saves connections. WebView2 keeps this site's session, cached
          POS and offline sale queue.
        </p>
      </div>
    </div>
  </figure>
</template>

<script setup>
import Icon from '../../frontend/src/components/Icon.vue'
</script>
