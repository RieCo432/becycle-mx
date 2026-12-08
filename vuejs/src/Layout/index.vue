<template>
  <main class="app-wrapper h-full flex flex-col">
    <Header
      :class="window.width > 1280 ? switchHeaderClass() : ''" />
    <!-- end header -->

    <Sidebar
      v-if="
        this.$store.themeSettingsStore.menuLayout === 'vertical' &&
        this.$store.themeSettingsStore.sidebarHidden === false &&
        window.width > 1280
      "
    />
    <!-- main sidebar end -->
    <Transition name="mobilemenu">
      <mobile-sidebar
        v-if="window.width <= 1280 && this.$store.themeSettingsStore.mobielSidebar"
      />
    </Transition>
    <Transition name="overlay-fade">
      <div
        v-if="window.width <= 1280 && this.$store.themeSettingsStore.mobielSidebar"
        class="overlay bg-slate-900 bg-opacity-70 backdrop-filter backdrop-blur-[3px] backdrop-brightness-10 fixed inset-0 z-[999]"
        @click="this.$store.themeSettingsStore.mobielSidebar = false"
      ></div>
    </Transition>
    <!--<Settings></Settings>-->
    <!-- mobile sidebar -->

    <div
      class="transition-all duration-150 flex-1"
      :class="window.width > 1280 ? switchHeaderClass() : ''">
      <div class="h-full page-content">
          <router-view v-slot="{ Component }">
            <transition name="router-animation" mode="out-in" appear>
              <component :is="Component"></component>
            </transition>
          </router-view>
      </div>
    </div>
    <Footer
      :class="window.width > 1280 ? switchHeaderClass() : ''"
      v-if="window.width > 768"
    />
  </main>
  <BugReportModal @bugReportSubmitted="bugReportSubmitted"/>
  <CookieBanner />
</template>
<script>
import Breadcrumbs from '@/components/Breadcrumbs';
import Footer from '../components/Footer';
import Header from '../components/Header';
import Settings from '../components/Settings';
import Sidebar from '../components/Sidebar/';
import window from '@/mixins/window';
import MobileSidebar from '@/components/Sidebar/MobileSidebar.vue';
import BugReportModal from '@/components/Modal/BugReportModal.vue';
import CookieBanner from '@/components/CookieBanner/index.vue';

export default {
  mixins: [window],
  components: {
    BugReportModal,
    Header,
    Footer,
    Sidebar,
    Settings,
    Breadcrumbs,
    MobileSidebar,
    CookieBanner,
  },
  methods: {
    switchHeaderClass() {
      if (
        this.$store.themeSettingsStore.menuLayout === 'horizontal' ||
        this.$store.themeSettingsStore.sidebarHidden
      ) {
        return 'ltr:ml-0 rtl:mr-0';
      } else if (this.$store.themeSettingsStore.sidebarCollasp) {
        return 'ltr:ml-[72px] rtl:mr-[72px]';
      } else {
        return 'ltr:ml-[248px] rtl:mr-[248px]';
      }
    },
    bugReportSubmitted(bugReport) {
      this.$store.bugReportingStore.bugReport = bugReport;
      this.$store.bugReportingStore.shouldUpdateBugReport = true;
      this.$store.bugReportingStore.closeModal();
    },
  },
};
</script>
<style lang="scss">
.transition-all {
  min-height: calc(100% - 133px);
}
.router-animation-enter-active {
  animation: coming 0.2s;
  animation-delay: 0.1s;
  opacity: 0;
}
.router-animation-leave-active {
  animation: going 0.2s;
}

@keyframes going {
  from {
    transform: translate3d(0, 0, 0) scale(1);
  }
  to {
    transform: translate3d(0, 4%, 0) scale(0.93);
    opacity: 0;
  }
}
@keyframes coming {
  from {
    transform: translate3d(0, 4%, 0) scale(0.93);
    opacity: 0;
  }
  to {
    transform: translate3d(0, 0, 0) scale(1);
    opacity: 1;
  }
}
@keyframes slideLeftTransition {
  0% {
    opacity: 0;
    transform: translateX(-20px);
  }
  100% {
    opacity: 1;
    transform: translateX(0px);
  }
}
.mobilemenu-enter-active {
  animation: slideLeftTransition 0.24s;
}

.mobilemenu-leave-active {
  animation: slideLeftTransition 0.24s reverse;
}

.page-content {
  @apply flex flex-col overflow-y-auto; // Add this
  @apply md:pt-6 md:pb-[80px] md:px-6 pt-[15px] px-[15px];
  min-height: calc(var(--vh, 1vh) * 100 - 133px);
}

</style>
