<script setup lang="ts">
import { nextTick, ref, useTemplateRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import AppButton from '@/components/base/AppButton.vue'
import FormField from '@/components/base/FormField.vue'
import TextInput from '@/components/base/TextInput.vue'
import { useText } from '@/composables/useText'
import { useUiStore } from '@/stores/ui'

/** Der eine Dialog der Oberfläche; natives `<dialog>` für Fokusfalle, Escape und Rückgabe des Fokus. */
const MAX_INPUT = 60

const { t } = useI18n()
const { text } = useText()
const ui = useUiStore()
const dialog = useTemplateRef('dialog')
const field = useTemplateRef('field')
const input = ref('')

watch(
  () => ui.dialog,
  async (options) => {
    if (!options) return dialog.value?.close()
    input.value = options.input?.value ?? ''
    await nextTick()
    if (!dialog.value?.open) dialog.value?.showModal()
    if (options.input) {
      field.value?.focus()
      field.value?.select()
    }
  },
  { flush: 'post' },
)
</script>

<template>
  <dialog ref="dialog" aria-labelledby="dialog-title" @cancel.prevent="ui.answer(null)" @click.self="ui.answer(null)">
    <form v-if="ui.dialog" @submit.prevent="ui.answer(input)">
      <h2 id="dialog-title">{{ text(ui.dialog.title) }}</h2>
      <div v-if="ui.dialog.body" class="body">
        <p v-for="(line, index) in ui.dialog.body" :key="index">{{ text(line) }}</p>
      </div>
      <FormField v-if="ui.dialog.input" v-slot="{ id }" :label="text(ui.dialog.input.label)">
        <TextInput :id="id" ref="field" v-model="input" :maxlength="MAX_INPUT" required />
      </FormField>
      <div class="actions">
        <AppButton :autofocus="ui.dialog.danger" @click="ui.answer(null)">{{ t('common.cancel') }}</AppButton>
        <AppButton type="submit" :variant="ui.dialog.danger ? 'danger' : 'primary'" :autofocus="!ui.dialog.danger">
          {{ text(ui.dialog.confirm) }}
        </AppButton>
      </div>
    </form>
  </dialog>
</template>

<style scoped>
dialog {
  width: min(26rem, calc(100vw - 2rem));
  padding: 0;
  border: 1px solid var(--line);
  border-radius: 16px;
  background: var(--surface);
  color: var(--ink);
  box-shadow: 0 24px 64px rgb(0 0 0 / 0.35);
}
dialog[open] {
  animation: rise 0.2s cubic-bezier(0.16, 1, 0.3, 1);
}
dialog::backdrop {
  background: rgb(12 16 20 / 0.55);
}
form {
  display: grid;
  gap: 1rem;
  padding: 1.25rem;
}
h2 {
  font-size: 1.125rem;
  line-height: 1.25;
  text-wrap: balance;
}
.body {
  display: grid;
  gap: 0.5rem;
  color: var(--muted);
  overflow-wrap: anywhere;
}
.actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 0.5rem;
}
</style>
