import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// Separate entries keep the phone apps independent of the till stores,
// IndexedDB, register initialization and offline sale queue.
export default defineConfig(({ mode }) => {
  const inventory = mode === 'inventory'
  const name = inventory ? 'inventory-dashboard' : 'dashboard'
  return {
    plugins: [vue()],
    base: '/assets/esafepos/pos/',
    publicDir: false,
    build: {
      outDir: '../esafepos/public/pos',
      emptyOutDir: false,
      rollupOptions: {
        input: inventory ? 'src/inventory/main.js' : 'src/dashboard/main.js',
        output: {
          entryFileNames: name + '.js',
          assetFileNames: name + '.[ext]',
        },
      },
    },
  }
})
