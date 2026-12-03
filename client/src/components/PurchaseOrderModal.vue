<template>
  <Teleport to="body">
    <Transition name="modal">
      <div v-if="isOpen && backlogItem" class="modal-overlay" @click="close">
        <div class="modal-container" @click.stop>
          <div class="modal-header">
            <h3 class="modal-title">{{ mode === 'create' ? 'Create Purchase Order' : 'Purchase Order' }}</h3>
            <button class="close-button" aria-label="Close" @click="close">
              <svg width="20" height="20" viewBox="0 0 20 20" fill="none">
                <path d="M15 5L5 15M5 5L15 15" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>
              </svg>
            </button>
          </div>

          <div class="modal-body">
            <div class="item-header">
              <div class="item-title-section">
                <h4 class="item-name">{{ translateProductName(backlogItem.item_name) }}</h4>
                <div class="item-sku">SKU: {{ backlogItem.item_sku }}</div>
                <div class="item-shortage">Shortage: {{ shortage }} units</div>
              </div>
              <span class="priority-badge" :class="backlogItem.priority">
                {{ backlogItem.priority }} Priority
              </span>
            </div>

            <!-- Create mode -->
            <form v-if="mode === 'create'" id="po-form" class="po-form" novalidate @submit.prevent="submit">
              <div class="form-field">
                <label for="po-supplier">Supplier name</label>
                <input id="po-supplier" v-model="form.supplier_name" type="text" required :disabled="submitting" />
              </div>

              <div class="form-row">
                <div class="form-field">
                  <label for="po-quantity">Quantity</label>
                  <input id="po-quantity" v-model.number="form.quantity" type="number" min="1" step="1" required :disabled="submitting" />
                  <div v-if="touched.quantity && !quantityValid" class="field-error">Enter a whole number of at least 1.</div>
                </div>
                <div class="form-field">
                  <label for="po-unit-cost">Unit cost</label>
                  <input id="po-unit-cost" v-model.number="form.unit_cost" type="number" min="0" step="0.01" required :disabled="submitting" @blur="touched.unit_cost = true" />
                  <div v-if="touched.unit_cost && !unitCostValid" class="field-error">Unit cost must be greater than 0.</div>
                </div>
              </div>

              <div class="form-field">
                <label for="po-date">Expected delivery date</label>
                <input id="po-date" v-model="form.expected_delivery_date" type="date" required :disabled="submitting" @blur="touched.expected_delivery_date = true" />
                <div v-if="touched.expected_delivery_date && !dateValid" class="field-error">Select a valid delivery date.</div>
              </div>

              <div class="form-field">
                <label for="po-notes">Notes (optional)</label>
                <textarea id="po-notes" v-model="form.notes" rows="3" :disabled="submitting"></textarea>
              </div>

              <div class="total-row">
                <span class="total-label">Total</span>
                <span class="total-value">{{ formatMoney(total) }}</span>
              </div>

              <div v-if="submitError" class="error-banner" role="alert">{{ submitError }}</div>
            </form>

            <!-- View mode -->
            <div v-else>
              <div v-if="viewLoading" class="state-message">Loading purchase order...</div>
              <div v-else-if="viewError" class="error-banner" role="alert">{{ viewError }}</div>
              <div v-else-if="purchaseOrder" class="info-grid">
                <div v-for="field in viewFields" :key="field.key" class="info-item" :class="{ wide: field.wide }">
                  <div class="info-label">{{ field.label }}</div>
                  <div class="info-value" :class="field.cls">
                    <span v-if="field.key === 'status'" class="badge" :class="statusClass">{{ field.value }}</span>
                    <template v-else>{{ field.value }}</template>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div class="modal-footer">
            <button type="button" class="btn-secondary" :disabled="submitting" @click="close">
              {{ mode === 'create' ? 'Cancel' : 'Close' }}
            </button>
            <button
              v-if="mode === 'create'"
              type="submit"
              form="po-form"
              class="btn-primary"
              :disabled="!formValid || submitting"
            >
              {{ submitting ? 'Creating...' : 'Create PO' }}
            </button>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup>
import { ref, reactive, computed, watch } from 'vue'
import { api } from '../api'
import { useI18n } from '../composables/useI18n'

const { translateProductName } = useI18n()

const props = defineProps({
  isOpen: { type: Boolean, default: false },
  backlogItem: { type: Object, default: null },
  mode: {
    type: String,
    default: 'create',
    validator: (v) => ['create', 'view'].includes(v)
  }
})

const emit = defineEmits(['close', 'po-created'])

const shortage = computed(() => {
  if (!props.backlogItem) return 0
  return props.backlogItem.quantity_needed - props.backlogItem.quantity_available
})

const emptyForm = () => ({
  supplier_name: '',
  quantity: Math.max(shortage.value, 1),
  unit_cost: null,
  expected_delivery_date: '',
  notes: ''
})

const form = reactive(emptyForm())
const touched = reactive({ quantity: false, unit_cost: false, expected_delivery_date: false })
const submitting = ref(false)
const submitError = ref('')

const purchaseOrder = ref(null)
const viewLoading = ref(false)
const viewError = ref('')

// Token to discard stale async results after close/reopen or item change
let requestToken = 0

const quantityValid = computed(() => Number.isInteger(form.quantity) && form.quantity >= 1)
const unitCostValid = computed(() => typeof form.unit_cost === 'number' && Number.isFinite(form.unit_cost) && form.unit_cost > 0)
const supplierValid = computed(() => form.supplier_name.trim().length > 0)
const dateValid = computed(() => {
  const value = form.expected_delivery_date
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value || '')) return false
  const d = new Date(`${value}T00:00:00Z`)
  return !isNaN(d.getTime()) && d.toISOString().slice(0, 10) === value
})
const formValid = computed(() => supplierValid.value && quantityValid.value && unitCostValid.value && dateValid.value)

const total = computed(() => {
  if (!quantityValid.value || !unitCostValid.value) return 0
  return form.quantity * form.unit_cost
})

const formatMoney = (value) => {
  const n = Number(value)
  if (!Number.isFinite(n)) return 'N/A'
  return n.toLocaleString('en-US', { style: 'currency', currency: 'USD' })
}

const formatDate = (value) => {
  if (!value) return 'N/A'
  const dateOnly = /^\d{4}-\d{2}-\d{2}$/.test(value)
  const d = new Date(dateOnly ? `${value}T00:00:00Z` : value)
  if (isNaN(d.getTime())) return 'N/A'
  return d.toLocaleDateString('en-US', {
    year: 'numeric',
    month: 'long',
    day: 'numeric',
    ...(dateOnly ? { timeZone: 'UTC' } : {})
  })
}

const statusClass = computed(() => {
  const s = (purchaseOrder.value?.status || '').toLowerCase()
  if (['received', 'delivered', 'completed'].includes(s)) return 'success'
  if (['cancelled', 'canceled', 'rejected'].includes(s)) return 'danger'
  if (['pending', 'draft'].includes(s)) return 'warning'
  return 'info'
})

const viewFields = computed(() => {
  const po = purchaseOrder.value
  if (!po) return []
  const lineTotal = Number(po.quantity) * Number(po.unit_cost)
  return [
    { key: 'id', label: 'PO ID', value: po.id, cls: 'mono' },
    { key: 'supplier_name', label: 'Supplier', value: po.supplier_name },
    { key: 'quantity', label: 'Quantity', value: `${po.quantity} units` },
    { key: 'unit_cost', label: 'Unit Cost', value: formatMoney(po.unit_cost) },
    { key: 'total', label: 'Total', value: formatMoney(lineTotal) },
    { key: 'expected_delivery_date', label: 'Expected Delivery', value: formatDate(po.expected_delivery_date) },
    { key: 'status', label: 'Status', value: po.status },
    { key: 'created_date', label: 'Created', value: formatDate(po.created_date) },
    { key: 'notes', label: 'Notes', value: po.notes || 'None', wide: true }
  ]
})

const loadPurchaseOrder = async () => {
  const token = ++requestToken
  purchaseOrder.value = null
  viewError.value = ''
  viewLoading.value = true
  try {
    const result = await api.getPurchaseOrderByBacklogItem(props.backlogItem.id)
    if (token !== requestToken) return
    purchaseOrder.value = result
  } catch (err) {
    if (token !== requestToken) return
    viewError.value = err.response?.data?.detail || 'Failed to load purchase order.'
    console.error('Failed to load purchase order:', err)
  } finally {
    if (token === requestToken) viewLoading.value = false
  }
}

const resetState = () => {
  requestToken++
  Object.assign(form, emptyForm())
  touched.quantity = false
  touched.unit_cost = false
  touched.expected_delivery_date = false
  submitting.value = false
  submitError.value = ''
  purchaseOrder.value = null
  viewError.value = ''
  viewLoading.value = false
}

watch(
  () => [props.isOpen, props.backlogItem, props.mode],
  () => {
    resetState()
    if (props.isOpen && props.backlogItem && props.mode === 'view') {
      loadPurchaseOrder()
    }
  },
  { immediate: true }
)

const submit = async () => {
  touched.quantity = true
  touched.unit_cost = true
  touched.expected_delivery_date = true
  if (!formValid.value || submitting.value) return

  const token = ++requestToken
  submitting.value = true
  submitError.value = ''
  try {
    const created = await api.createPurchaseOrder({
      backlog_item_id: props.backlogItem.id,
      supplier_name: form.supplier_name.trim(),
      quantity: form.quantity,
      unit_cost: form.unit_cost,
      expected_delivery_date: form.expected_delivery_date,
      notes: form.notes.trim() || null
    })
    if (token !== requestToken) return
    emit('po-created', created)
  } catch (err) {
    if (token !== requestToken) return
    const detail = err.response?.data?.detail
    submitError.value = typeof detail === 'string' ? detail : 'Failed to create purchase order. Please try again.'
    console.error('Failed to create purchase order:', err)
  } finally {
    if (token === requestToken) submitting.value = false
  }
}

const close = () => {
  emit('close')
}
</script>

<style scoped>
.modal-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.5);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 2000;
  padding: 1rem;
}

.modal-container {
  background: white;
  border-radius: 12px;
  box-shadow: 0 20px 50px rgba(0, 0, 0, 0.15);
  max-width: 640px;
  width: 100%;
  max-height: 90vh;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

.modal-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 1.5rem;
  border-bottom: 1px solid #e2e8f0;
}

.modal-title {
  font-size: 1.25rem;
  font-weight: 700;
  color: #0f172a;
  letter-spacing: -0.025em;
}

.close-button {
  background: none;
  border: none;
  color: #64748b;
  cursor: pointer;
  padding: 0.5rem;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 6px;
  transition: all 0.15s ease;
}

.close-button:hover {
  background: #f1f5f9;
  color: #0f172a;
}

.modal-body {
  flex: 1;
  overflow-y: auto;
  padding: 2rem;
}

.item-header {
  display: flex;
  align-items: flex-start;
  gap: 1.25rem;
  padding-bottom: 1.5rem;
  border-bottom: 1px solid #e2e8f0;
  margin-bottom: 1.5rem;
}

.item-title-section {
  flex: 1;
  min-width: 0;
}

.item-name {
  font-size: 1.375rem;
  font-weight: 700;
  color: #0f172a;
  margin: 0 0 0.5rem 0;
}

.item-sku {
  font-size: 0.875rem;
  color: #64748b;
  font-family: 'Monaco', 'Courier New', monospace;
}

.item-shortage {
  margin-top: 0.5rem;
  font-size: 0.875rem;
  font-weight: 600;
  color: #dc2626;
}

.priority-badge {
  padding: 0.5rem 1rem;
  border-radius: 6px;
  font-size: 0.875rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.025em;
  flex-shrink: 0;
}

.priority-badge.high {
  background: #fecaca;
  color: #991b1b;
}

.priority-badge.medium {
  background: #fed7aa;
  color: #92400e;
}

.priority-badge.low {
  background: #dbeafe;
  color: #1e40af;
}

.po-form {
  display: flex;
  flex-direction: column;
  gap: 1.25rem;
}

.form-row {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 1rem;
}

.form-field {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}

.form-field label {
  font-size: 0.813rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: #64748b;
}

.form-field input,
.form-field textarea {
  padding: 0.625rem 0.75rem;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  font-size: 0.938rem;
  font-family: inherit;
  color: #0f172a;
  background: white;
  transition: border-color 0.15s ease, box-shadow 0.15s ease;
}

.form-field textarea {
  resize: vertical;
}

.form-field input:focus,
.form-field textarea:focus {
  outline: none;
  border-color: #3b82f6;
  box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.15);
}

.form-field input:disabled,
.form-field textarea:disabled {
  background: #f1f5f9;
  cursor: not-allowed;
}

.field-error {
  font-size: 0.813rem;
  color: #dc2626;
}

.total-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 1rem 1.25rem;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
}

.total-label {
  font-size: 0.813rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: #64748b;
}

.total-value {
  font-size: 1.5rem;
  font-weight: 700;
  color: #0f172a;
}

.error-banner {
  padding: 0.75rem 1rem;
  background: #fef2f2;
  border: 1px solid #fecaca;
  border-radius: 8px;
  color: #991b1b;
  font-size: 0.875rem;
}

.state-message {
  padding: 2rem 0;
  text-align: center;
  color: #64748b;
}

.info-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 1.5rem;
}

.info-item {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}

.info-item.wide {
  grid-column: 1 / -1;
}

.info-label {
  font-size: 0.813rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: #64748b;
}

.info-value {
  font-size: 0.938rem;
  color: #0f172a;
  font-weight: 500;
  white-space: pre-wrap;
  word-break: break-word;
}

.info-value.mono {
  font-family: 'Monaco', 'Courier New', monospace;
  color: #2563eb;
}

.badge {
  display: inline-block;
  padding: 0.25rem 0.75rem;
  border-radius: 6px;
  font-size: 0.813rem;
  font-weight: 600;
  text-transform: capitalize;
}

.badge.success {
  background: #dcfce7;
  color: #166534;
}

.badge.info {
  background: #dbeafe;
  color: #1e40af;
}

.badge.warning {
  background: #fef3c7;
  color: #92400e;
}

.badge.danger {
  background: #fecaca;
  color: #991b1b;
}

.modal-footer {
  padding: 1.5rem;
  border-top: 1px solid #e2e8f0;
  display: flex;
  justify-content: flex-end;
  gap: 0.75rem;
}

.btn-secondary,
.btn-primary {
  padding: 0.625rem 1.25rem;
  border-radius: 8px;
  font-weight: 500;
  font-size: 0.875rem;
  cursor: pointer;
  transition: all 0.15s ease;
  font-family: inherit;
}

.btn-secondary {
  background: #f1f5f9;
  border: 1px solid #e2e8f0;
  color: #334155;
}

.btn-secondary:hover:not(:disabled) {
  background: #e2e8f0;
  border-color: #cbd5e1;
}

.btn-primary {
  background: #0f172a;
  border: 1px solid #0f172a;
  color: white;
}

.btn-primary:hover:not(:disabled) {
  background: #1e293b;
}

.btn-primary:disabled,
.btn-secondary:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

/* Modal transition animations */
.modal-enter-active,
.modal-leave-active {
  transition: opacity 0.2s ease;
}

.modal-enter-from,
.modal-leave-to {
  opacity: 0;
}

.modal-enter-active .modal-container,
.modal-leave-active .modal-container {
  transition: transform 0.2s ease;
}

.modal-enter-from .modal-container,
.modal-leave-to .modal-container {
  transform: scale(0.95);
}
</style>
