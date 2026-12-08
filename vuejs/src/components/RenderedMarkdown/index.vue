<template>
  <div class="rendered-markdown">
    <div v-if="rendered" class="text-slate-700 dark:text-slate-300" v-html="rendered"/>
    <p v-else class="text-sm text-slate-500 dark:text-slate-400">
      This page will be published here soon.
    </p>
  </div>
</template>
<script>
import {marked} from 'marked';
import DOMPurify from 'dompurify';

export default {
  name: 'RenderedMarkdown',
  props: {
    content: {
      type: String,
      default: '',
    },
  },
  computed: {
    rendered() {
      if (!this.content) {
        return '';
      }
      return DOMPurify.sanitize(marked.parse(this.content));
    },
  },
};
</script>
<style scoped lang="scss">
// Tailwind's preflight strips default text styling, so give the rendered
// Markdown back the bits a policy document needs.
.rendered-markdown {
  :deep(h1) {
    @apply text-3xl font-semibold mt-2 mb-4 text-slate-900 dark:text-slate-300;
  }
  :deep(h2) {
    @apply text-xl font-semibold mt-6 mb-3 text-slate-900 dark:text-slate-300;
  }
  :deep(p) {
    @apply my-3 leading-relaxed;
  }
  :deep(ul) {
    @apply my-3 list-disc pl-6 space-y-1;
  }
  :deep(strong) {
    @apply font-semibold;
  }
  :deep(em) {
    @apply italic;
  }
  :deep(a) {
    @apply text-blue-500;
  }
}
</style>
