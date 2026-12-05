<template>
  <div class="flex items-center justify-center min-h-[50vh]">
    <p class="text-slate-600 dark:text-slate-300">Signing you in…</p>
  </div>
</template>

<script>
import requests from '@/requests';
import {useCredentialsStore} from '@/store/credentialsStore';
import {useToast} from 'vue-toastification';
import {useRouter, useRoute} from 'vue-router';
import {onMounted} from 'vue';

const credentialsStore = useCredentialsStore();

// #514: the frontend's half of the third-party sign-in flow. The API's
// /public/auth/{provider}/callback finishes the OAuth exchange and lands the
// browser here with ?token=<bearer token> (and optionally ?next_url=). A
// failed/cancelled sign-in is sent to the client login page instead, which
// shows the error.
export default {
  setup() {
    const router = useRouter();
    const route = useRoute();
    const toast = useToast();

    onMounted(() => {
      const token = route.query.token;
      const nextUrl = route.query.next_url || route.query.nextUrl;

      if (!token) {
        toast.error('Sign-in did not complete. Please try again.', {timeout: 5000});
        router.replace('/clients/login');
        return;
      }

      credentialsStore.login(token, 'client');
      requests.getClientMe().then((response) => {
        credentialsStore.setName(response.data['firstName'] + ' ' + response.data['lastName']);
        // router.replace keeps the token out of the final history entry.
        router.replace(nextUrl || '/me');
      }).catch(() => {
        credentialsStore.logout();
        toast.error('Sign-in did not complete. Please try again.', {timeout: 5000});
        router.replace('/clients/login');
      });
    });

    return {};
  },
};
</script>
