<template>
  <div
    v-if="visible"
    role="region"
    aria-label="Cookies and local storage notice"
    class="fixed bottom-0 inset-x-0 z-[1000] border-t border-slate-200 bg-white shadow-base dark:border-slate-700 dark:bg-slate-800"
  >
    <div class="mx-auto flex max-w-4xl flex-col items-center gap-3 px-6 py-4 md:flex-row md:items-center">
      <p class="text-sm text-slate-700 dark:text-slate-300">
        <strong>About cookies and local storage.</strong> This site uses your browser's local storage to
        keep you signed in and to remember your display preferences<span v-if="hasThirdPartyLogin">, and
        a few short-lived, secure cookies when you sign in with Google, Microsoft or Facebook</span>.
        We don't use tracking cookies, analytics or advertising.
      </p>
      <div class="flex shrink-0 items-center gap-4">
        <router-link to="/privacy-policy" class="text-sm text-blue-500 hover:underline">
          Privacy policy
        </router-link>
        <DashButton text="OK" btnClass="bg-primary-500 text-white" @click="dismiss" />
      </div>
    </div>
  </div>
</template>
<script>
import DashButton from '@/components/Button/index.vue';
import {HAS_THIRD_PARTY_LOGIN} from '@/organisation';

const DISMISS_KEY = 'cookieNoticeSeen';

export default {
  name: 'CookieBanner',
  components: {
    DashButton,
  },
  computed: {
    hasThirdPartyLogin: () => HAS_THIRD_PARTY_LOGIN,
  },
  data() {
    return {
      visible: false,
    };
  },
  created() {
    // Show unless the visitor has already acknowledged the notice. Read storage
    // defensively so a privacy setting (e.g. a storage-quota error in private
    // mode) can never crash the app on load.
    let seen = false;
    try {
      seen = localStorage.getItem(DISMISS_KEY) === 'true';
    } catch {
      seen = false;
    }
    this.visible = !seen;
  },
  methods: {
    dismiss() {
      try {
        localStorage.setItem(DISMISS_KEY, 'true');
      } catch {
        // Storage unavailable (e.g. quota / private mode): just hide it for
        // this visit rather than breaking the app.
      }
      this.visible = false;
    },
  },
};
</script>
<style scoped lang="scss"></style>
