<script>
import Card from '@/components/Card/index.vue';
import RenderedMarkdown from '@/components/RenderedMarkdown/index.vue';
import {volunteerPrivacyPolicy} from '@/content';
import {HAS_AI} from '@/organisation';

export default {
  name: 'volunteerPrivacyPolicy',
  components: {Card, RenderedMarkdown},
  computed: {
    hasAi: () => HAS_AI,
  },
  data() {
    return {
      content: volunteerPrivacyPolicy,
    };
  },
};
</script>

<template>
  <div class="grid grid-cols-12 gap-5">
    <div class="col-span-12">
      <Card title="Volunteer Privacy Policy">
        <RenderedMarkdown :content="content"/>
        <h4 class="policy-cross-link text-sm text-slate-500 dark:text-slate-400">
          Community members have their own privacy policy — see the
          <router-link to="/privacy-policy/community" class="text-blue-500">community privacy policy</router-link>.
          <span v-if="hasAi">
            Our approach to AI is explained on the
            <router-link to="/about-our-ai" class="text-blue-500">About our AI</router-link> page.
          </span>
        </h4>
      </Card>
    </div>
  </div>
</template>

<style scoped lang="scss">
.policy-cross-link {
  @apply mt-8;
}
</style>
