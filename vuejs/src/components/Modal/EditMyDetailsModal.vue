<script>
import Modal from '@/components/Modal/Modal.vue';
import Button from '@/components/Button/index.vue';
import TextInput from '@/components/TextInput/index.vue';
import Switch from '@/components/Switch';
import * as yup from 'yup';
import {useField, useForm} from 'vee-validate';
import requests from '@/requests';
import {useToast} from 'vue-toastification';
import {ref, toRef} from 'vue';

const toast = useToast();

export default {
  name: 'EditMyDetailsModal',
  components: {TextInput, Button, Modal, Switch},
  setup(props, context) {
    const closeModal = toRef(props, 'closeModal');
    const client = toRef(props, 'client');
    const nameChangeSchema = yup.object().shape({
      firstName: yup.string().required('First name is required'),
      lastName: yup.string().required('Last name is required'),
    });

    const {handleSubmit} = useForm({
      validationSchema: nameChangeSchema,
      keepValuesOnUnmount: true,
    });

    const {value: firstName, errorMessage: firstNameError} = useField('firstName');
    const {value: lastName, errorMessage: lastNameError} = useField('lastName');

    // #515 E-7: the "we replied" chat nudge opt-out, sent with the same
    // form as the names. Defaults to on until the client object loads.
    const emailNotificationsEnabled = ref(true);

    const submitChangeNames = handleSubmit(() => {
      requests.patchChangeNames({
        firstName: firstName.value,
        lastName: lastName.value,
        emailNotificationsEnabled: emailNotificationsEnabled.value,
      }).then((response) => {
        toast.success('Details Updated!', {timeout: 2000});
        context.emit('clientDetailsUpdated', response.data);
      }).catch((error) => {
        toast.error(error.response.data.detail.description, {timeout: 2000});
        firstName.value = client.value.firstName;
        lastName.value = client.value.lastName;
        emailNotificationsEnabled.value = client.value.emailNotificationsEnabled ?? true;
      }).finally(() => {
        closeModal.value();
      });
    });
    return {
      firstName,
      firstNameError,
      lastName,
      lastNameError,
      emailNotificationsEnabled,
      submitChangeNames,
    };
  },
  emits: [
    'clientDetailsUpdated',
  ],
  props: {
    client: {
      type: Object,
      required: true,
    },
    showModal: {
      type: Boolean,
      required: true,
    },
    closeModal: {
      type: Function,
      required: false,
    },
  },
  mounted() {
    this.firstName = this.client.firstName;
    this.lastName = this.client.lastName;
    this.emailNotificationsEnabled = this.client.emailNotificationsEnabled ?? true;
  },
};
</script>

<template>
  <Modal :active-modal="showModal" @close="closeModal" title="Edit Details">
    <form @submit.prevent="submitChangeNames">
      <div class="grid grid-cols-12 gap-5">
        <div class="md:col-span-6 col-span-12">
          <TextInput
              label="First Name"
              type="text"
              placeholder="First Name"
              name="firstName"
              v-model="firstName"
              :error="firstNameError"
          />
        </div>
        <div class="md:col-span-6 col-span-12">
          <TextInput
              label="Last Name"
              type="text"
              placeholder="Last Name"
              name="lastName"
              v-model="lastName"
              :error="lastNameError"
          />
        </div>
        <div class="col-span-12">
          <Switch
              label="Email me when there's a new reply in my chat"
              name="emailNotificationsEnabled"
              v-model="emailNotificationsEnabled"
          />
        </div>
        <div class="col-span-12">
          <Button type="submit" class="btn btn-dark block w-full text-center">
            Submit
          </Button>
        </div>
      </div>
    </form>
  </Modal>
</template>

<style scoped lang="scss">

</style>
