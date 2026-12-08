<script>
import Card from '@/components/Card/index.vue';
import {HAS_AI} from '@/organisation';

export default {
  name: 'dataPolicy',
  components: {Card},
  computed: {
    hasAi: () => HAS_AI,
  },
};
</script>

<template>
    <div class="grid grid-cols-12 gap-5">
        <div class="lg:col-span-6 col-span-12">
            <Card title="Community" class="dark:text-slate-300 text-slate-700">
              <h4 class="dark:text-slate-300 text-slate-700">
                To view the full privacy policy for community members, please click
                  <router-link to="/privacy-policy/community" class="text-blue-500">here</router-link>.
              </h4>
            </Card>
        </div>
        <div class="lg:col-span-6 col-span-12">
          <Card title="Volunteers">
            <h4 class="dark:text-slate-300 text-slate-700">
              To view the full privacy policy for volunteers, please click
                <router-link to="/privacy-policy/volunteer" class="text-blue-500">here</router-link>.
            </h4>
          </Card>
        </div>
        <!-- #511 D-7: the "AI" card joins the hub; the AI page links back.
             Hidden for orgs without the AI assistant (e.g. belfastcyclecoop). -->
        <div v-if="hasAi" class="lg:col-span-6 col-span-12">
          <Card title="AI">
            <h4 class="dark:text-slate-300 text-slate-700">
              To view how we use AI, please click
                <router-link to="/about-our-ai" class="text-blue-500">here</router-link>.
            </h4>
          </Card>
        </div>
    </div>
</template>

<style scoped lang="scss">

</style>
