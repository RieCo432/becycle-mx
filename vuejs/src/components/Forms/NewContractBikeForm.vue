<script setup>

import ComboboxTextInput from '@/components/ComboboxTextInput/ComboboxTextInput.vue';
import TextInput from '@/components/TextInput/index.vue';
import Checkbox from '@/components/Checkbox/index.vue';
import DashButton from '@/components/Button/index.vue';
import ComboboxColourPicker from '@/components/ComboBoxColourPicker/ComboboxColourPicker.vue';
import ColourSetSuggestion from '@/components/ComboBoxColourPicker/ColourSetSuggestion.vue';
import BikeOverviewCard from '@/components/Card/BikeOverviewCard.vue';
import {ErrorMessage, useField, useForm} from 'vee-validate';
import {onMounted, ref, watch} from 'vue';
import {useToast} from 'vue-toastification';
import * as yup from 'yup';
import {debounce} from 'lodash-es';
import requests from '@/requests';
import FormStepNavigation from '@/components/Forms/FormStepNavigation.vue';
import levenshtein from '@/util/levenshtein';
import colourSuggestionSort from '@/util/colourSuggestionSort';
import {useRoute} from 'vue-router';

const toast = useToast();
const route = useRoute();

const emit = defineEmits(['goBack', 'update:draft']);
const props = defineProps({
  contract: {
    type: Object,
    required: true,
  },
});

const bikeSuggestions = ref([]);

const makeSuggestions = ref([]);
const modelSuggestions = ref([]);
const coloursSuggestions = ref([]);
const serialNumberSuggestions = ref([]);

const filteredMakeSuggestions = ref([]);
const filteredModelSuggestions = ref([]);
const filteredSerialNumberSuggestions = ref([]);
const filteredColoursSuggestions = ref([]);

const processingSubmit = ref(false);
function checkCurrentlyProcessing() {
  if (processingSubmit.value) {
    toast.warning('Please wait for the previous action to complete');
    return true;
  }
  return false;
}

const bikeSchema = yup.object().shape({
  makeNotInList: yup.boolean(),
  make: yup.string().required(' Make is required').when('makeNotInList', {
    is: true,
    then: (schema) => schema,
    otherwise: (schema) => schema.oneOf(makeSuggestions.value, 'Please choose a value from the list, or add a new make.'),
  }),
  model: yup.string().required(' Model is required ').when('modelNotInList', {
    is: true,
    then: (schema) => schema,
    otherwise: (schema) => schema.oneOf(modelSuggestions.value, 'Please choose a value from the list, or add a new model.'),
  }),
  colours: yup.array().required('Colour is required').max(3, 'Maximum of 3 colours.').min(1, 'Minimum of 1 colour.'),
  decals: yup.string().nullable(),
  serialNumber: yup.string().required(' Serial Number is required '),
  bikePhotoTaken: yup.boolean().oneOf([true], 'Must take a photo of the bike').required('Must take a photo of the bike'),
  stickerOnBike: yup.boolean()
    .oneOf([true], `Must put a ${import.meta.env.VITE_COMMON_NAME} sticker on bike`)
    .required(`Must put a ${import.meta.env.VITE_COMMON_NAME} sticker on bike`),
  matchWithBikeId: yup.string().required(' Select one option.'),
});

const {handleSubmit} = useForm({
  validationSchema: bikeSchema,
  keepValuesOnUnmount: true,
});

const {value: make, errorMessage: makeError} = useField('make');
const {value: makeNotInList} = useField('makeNotInList');
const {value: model, errorMessage: modelError} = useField('model');
const {value: modelNotInList} = useField('modelNotInList');
const {value: colours, errorMessage: coloursError} = useField('colours');
const {value: decals, errorMessage: decalsError} = useField('decals');
const {value: serialNumber, errorMessage: serialNumberError} = useField('serialNumber');
const {value: bikePhotoTaken, errorMessage: bikePhotoTakenError} = useField('bikePhotoTaken');
const {value: stickerOnBike, errorMessage: stickerOnBikeError} = useField('stickerOnBike');
const {value: matchWithBikeId, errorMessage: matchWithBikeIdError} = useField('matchWithBikeId');
makeNotInList.value = false;
modelNotInList.value = false;


function setDraftBike(bike) {
  requests.putDraftContractBike(props.contract.id, bike.id)
    .then((response) => {
      emit('update:draft', response.data);
      toast.success('Bike Updated!', {timeout: 5000});
    })
    .catch((error) => {
      toast.error(error.response.data.detail.description, {timeout: 5000});
    })
    .finally(() => {
      processingSubmit.value = false;
    });
}

const submit = handleSubmit(() => {
  if (checkCurrentlyProcessing()) return;
  processingSubmit.value = true;

  if (matchWithBikeId.value === 'new') {
    requests.postNewBike(make.value, model.value, colours.value, decals.value, serialNumber.value, 'rental')
      .then((response) => {
        toast.success('New Bike Created!', {timeout: 1000});
        setDraftBike(response.data);
      })
      .catch((error) => {
        toast.error(error.response.data.detail.description, {timeout: 5000});
      });
  } else {
    requests.getBike(matchWithBikeId.value)
      .then((response) => {
        setDraftBike(response.data);
      })
      .catch((error) => {
        toast.error(error.response.data.detail.description, {timeout: 5000});
      });
  }
});

function filterAndSortColourSuggestions() {
  filteredColoursSuggestions.value = coloursSuggestions.value
    .toSorted((a, b) => colourSuggestionSort
      .colourSuggestionSort(a, b, colours.value))
    .slice(0, 6);
}


onMounted(() => {
  if (props.contract.bike) {
    make.value = props.contract.bike.make;
    makeNotInList.value = !makeSuggestions.value.includes(make.value);
    model.value = props.contract.bike.model;
    modelNotInList.value = !modelSuggestions.value.includes(model.value);
    colours.value = props.contract.bike.colours ?? [];
    decals.value = props.contract.bike.decals;
    serialNumber.value = props.contract.bike.serialNumber;
    bikePhotoTaken.value = props.contract.bikeId != null;
    stickerOnBike.value = props.contract.bikeId != null;
    matchWithBikeId.value = props.contract.bikeId;
    bikeSuggestions.value = [props.contract.bike];

    fetchMakeSuggestions();
    fetchModelSuggestions();
    fetchSerialNumberSuggestions();
    fetchColoursSuggestions();
  }
});

watch(props.contract, async (newValue) => {
  if (newValue.bike) {
    make.value = newValue.bike.make;
    model.value = newValue.bike.model;
    colours.value = newValue.bike.colours ?? [];
    decals.value = newValue.bike.decals;
    serialNumber.value = newValue.bike.serialNumber;
    bikePhotoTaken.value = newValue.bikeId != null;
    stickerOnBike.value = newValue.bikeId != null;
    matchWithBikeId.value = newValue.bike.id;
    bikeSuggestions.value = [newValue.bike];

    fetchMakeSuggestions();
    fetchModelSuggestions();
    fetchSerialNumberSuggestions();
    fetchColoursSuggestions();
  }
});

watch(make, async (newValue) => {
  tryMatchingBikeDebounced();
  levenshtein.filterSort(makeSuggestions.value, make.value, 4)
    .then((result) => {
      filteredMakeSuggestions.value = result.slice(0, 6);
    });
});

watch(model, async (newValue) => {
  tryMatchingBikeDebounced();
  levenshtein.filterSort(modelSuggestions.value, model.value, 4)
    .then((result) => {
      filteredModelSuggestions.value = result.slice(0, 6);
    });
});

watch(serialNumber, async (newValue) => {
  tryMatchingBikeDebounced();
  levenshtein.filterSort(serialNumberSuggestions.value, serialNumber.value, 4)
    .then((result) => {
      filteredSerialNumberSuggestions.value = result.slice(0, 6);
    });
});

watch(colours, async (newValue) => {
  tryMatchingBikeDebounced();
  filterAndSortColourSuggestions();
});


function selectionHeading() {
  if (bikeSuggestions.value.length === 1) return 'Use this bike, or create a new one?';
  return 'Which bike is this — or create a new one?';
}

function tryMatchingBike() {
  if (make.value &&
    make.value !== '' &&
    model.value &&
    model.value !== '' &&
    colours.value &&
    colours.value.length > 0) {
    const serial = (serialNumber.value && serialNumber.value !== '') ? serialNumber.value : null;
    requests.findBikes(make.value, model.value, null, colours.value.map((c) => c.hex), serial, [])
      .then((response) => {
        const candidates = response.data || [];
        bikeSuggestions.value = candidates;
        // If the currently selected candidate is no longer in the results, drop the
        // selection so the volunteer has to re-choose (a candidate or "Create New Bike").
        // A deliberate "Create New Bike" choice is always preserved.
        if (matchWithBikeId.value && matchWithBikeId.value !== 'new' &&
            !candidates.some((b) => b.id === matchWithBikeId.value)) {
          matchWithBikeId.value = '';
        }
      })
      .catch(() => {
        bikeSuggestions.value = [];
        if (matchWithBikeId.value && matchWithBikeId.value !== 'new') {
          matchWithBikeId.value = '';
        }
      });
  } else {
    bikeSuggestions.value = [];
  }
}
const tryMatchingBikeDebounced = debounce(tryMatchingBike, 500, {leading: false, trailing: true});

watch(matchWithBikeId, (newId) => {
  if (newId && newId !== 'new') {
    const selected = bikeSuggestions.value.find((b) => b.id === newId);
    if (!selected) return;
    // Populate the details with the selected bike's actual data so the form
    // matches the bike being linked (and satisfies the required-serial rule
    // without the volunteer knowing it). Mirrors how onMounted fills the form
    // from a contract's existing bike, including the "Add New" flags.
    make.value = selected.make;
    makeNotInList.value = !makeSuggestions.value.includes(selected.make);
    model.value = selected.model;
    modelNotInList.value = !modelSuggestions.value.includes(selected.model);
    colours.value = selected.colours ?? [];
    decals.value = selected.decals ?? '';
    serialNumber.value = selected.serialNumber ?? '';
  }
  // Selecting "Create a new bike" leaves every field as-is — the volunteer
  // creates the new bike with whatever is in the form and edits as needed.
});

function selectBike(id) {
  matchWithBikeId.value = id;
}

function selectNewBike() {
  matchWithBikeId.value = 'new';
}

function fetchMakeSuggestions() {
  if (make.value && make.value !== '') {
    requests.getBikeMakeSuggestions(make.value.toLowerCase(), 4)
      .then((response) => {
        makeSuggestions.value = response.data;
      });
  }
}
const fetchMakeSuggestionsDebounced = debounce(fetchMakeSuggestions, 500, {leading: true, trailing: true});

function fetchModelSuggestions() {
  if (model.value && model.value !== '') {
    requests.getBikeModelSuggestions(model.value.toLowerCase(), 4)
      .then((response) => {
        modelSuggestions.value = response.data;
      });
  }
}
const fetchModelSuggestionsDebounced = debounce(fetchModelSuggestions, 500, {leading: true, trailing: true});


function fetchSerialNumberSuggestions() {
  if (serialNumber.value && serialNumber.value !== '') {
    requests.getBikeSerialNumberSuggestions(serialNumber.value.toLowerCase(), 4)
      .then((response) => {
        serialNumberSuggestions.value = response.data;
      });
  }
}
const fetchSerialNumberSuggestionsDebounced = debounce(fetchSerialNumberSuggestions, 500, {leading: true, trailing: true});

function fetchColoursSuggestions() {
  if (colours.value && colours.value.length > 0) {
    requests.getBikeColoursSuggestions(colours.value.map((c) => c.hex)
      .join('|'), 2).then((response) => {
      coloursSuggestions.value = response.data;
    });
  }
}
const fetchColoursSuggestionsDebounced = debounce(fetchColoursSuggestions, 500, {leading: true, trailing: true});


function getEmptyBike() {
  return {
    make: null,
    model: null,
    colours: [],
    serialNumber: null,
    decals: null,
  };
}

function selectMake(event, i) {
  const draft = props.contract;
  if (draft.bike == null) draft.bike = getEmptyBike();
  if (i !== -1) {
    make.value = draft.bike.make = filteredMakeSuggestions.value[i];
  } else {
    make.value = draft.bike.make = make.value;
  }
  emit('update:draft', props.contract);
}

function selectModel(event, i) {
  const draft = props.contract;
  if (draft.bike == null) draft.bike = getEmptyBike();
  if (i !== -1) {
    model.value = draft.bike.model = filteredModelSuggestions.value[i];
  } else {
    model.value = draft.bike.model = model.value;
  }
  emit('update:draft', props.contract);
}

function selectSerialNumber(event, i) {
  const draft = props.contract;
  if (draft.bike == null) draft.bike = getEmptyBike();
  if (i !== -1) {
    serialNumber.value = draft.bike.serialNumber = filteredSerialNumberSuggestions.value[i];
  } else {
    serialNumber.value = draft.bike.serialNumber = serialNumber.value;
  }
  emit('update:draft', props.contract);
}

function selectColours(event, i) {
  const draft = props.contract;
  if (draft.bike == null) draft.bike = getEmptyBike();
  if (i !== -1) {
    colours.value = draft.bike.colours = filteredColoursSuggestions.value[i];
  } else {
    colours.value = draft.bike.colours = colours.value;
  }
  emit('update:draft', props.contract);
}

if (route.query.bikeId) {
  requests.getBike(route.query.bikeId)
    .then((response) => {
      const draft = props.contract;
      draft.bike = response.data;
      emit('update:draft', draft);
      makeSuggestions.value.push(response.data.make);
      modelSuggestions.value.push(response.data.model);
      matchWithBikeId.value = response.data.id;
      bikeSuggestions.value = [response.data];
    })
    .catch((error) => {
      toast.error(error.response.data.detail.description, {timeout: 5000});
    });
}

function goBack() {
  if (checkCurrentlyProcessing()) return;
  emit('goBack');
}


</script>

<template>
  <form @submit.prevent="submit" @keydown.enter="() => {}">
    <div class="grid grid-cols-1 md:grid-cols-2 2xl:grid-cols-3 gap-5 items-start">
      <div class="col-span-full md:col-span-1 grid grid-cols-6 gap-5">
        <div class="col-span-full">
          <h4 class="text-base text-slate-800 dark:text-slate-300 mb-2">
            Enter the bike's details
          </h4>
        </div>
        <div class="col-span-4">
          <ComboboxTextInput
            :allow-new="makeNotInList"
            :field-model-value="make"
            :suggestions="filteredMakeSuggestions"
            :selected-callback="selectMake"
            label="Make"
            type="text"
            placeholder="Make"
            name="make"
            v-model="make"
            :error="makeError"
            @input="fetchMakeSuggestionsDebounced"
          />
        </div>
        <div class="col-span-2">
          <label
            class="flex-0 mr-6 w-[140px] break-words ltr:inline-block rtl:block input-label">
            Add New
          </label>
          <DashButton
            :class="`btn-sm ${makeNotInList
                            ? 'bg-success-500 dark:bg-success-500'
                            : 'bg-primary-500 dark:bg-primary-500'} w-full`"
            :icon="makeNotInList ? 'heroicons-outline:check' : 'heroicons-outline:plus'"
            @click.prevent="() => {makeNotInList = !makeNotInList}"
          />
        </div>
        <div class="col-span-4">
          <ComboboxTextInput
            :allow-new="modelNotInList"
            :field-model-value="model"
            :suggestions="filteredModelSuggestions"
            :selected-callback="selectModel"
            label="Model"
            type="text"
            placeholder="Model"
            name="model"
            v-model="model"
            :error="modelError"
            @input="fetchModelSuggestionsDebounced"
          />
        </div>
        <div class="col-span-2">
          <label
            class="flex-0 mr-6 w-[140px] break-words ltr:inline-block rtl:block input-label">
            Add New
          </label>
          <DashButton
            :class="`btn-sm ${modelNotInList
                            ? 'bg-success-500 dark:bg-success-500'
                            : 'bg-primary-500 dark:bg-primary-500'} w-full`"
            :icon="modelNotInList ? 'heroicons-outline:check' : 'heroicons-outline:plus'"
            @click.prevent="() => {modelNotInList = !modelNotInList}"
          />
        </div>
        <div class="col-span-6">
          <ComboboxColourPicker
            :suggestions="filteredColoursSuggestions"
            :selected-callback="selectColours"
            :allow-new=true
            :error="coloursError"
            label="Colours"
            name="colours"
            @update:modelValue="(newValue) => {fetchColoursSuggestionsDebounced(); }"
            v-model="colours"
            @click.prevent="() => {}"
          >
            <template #suggestion="{ suggestion, active }">
              <ColourSetSuggestion
                :suggestion="suggestion"
                :active="active"/>
            </template>
          </ComboboxColourPicker>
        </div>
        <div class="col-span-6">
          <TextInput
            label="Decals"
            type="text"
            placeholder="Decals"
            name="decals"
            v-model="decals"
            :error="decalsError"
          />
        </div>
        <div class="col-span-6">
          <ComboboxTextInput
            :field-model-value="serialNumber"
            :suggestions="filteredSerialNumberSuggestions"
            :selected-callback="selectSerialNumber"
            label="Serial Number"
            type="text"
            placeholder="Serial Number"
            name="serialnumber"
            v-model="serialNumber"
            :error="serialNumberError"
            @input="fetchSerialNumberSuggestionsDebounced"
          />
        </div>
        <div class="col-span-3">
          <Checkbox
            label="Photo of bike taken?"
            name="bikePhotoTaken"
            activeClass="ring-primary-500 bg-primary-500"
            v-model="bikePhotoTaken"
            :error="bikePhotoTakenError"/>
          <ErrorMessage name="bikePhotoTaken" :error="bikePhotoTakenError" class="text-danger-500"/>
        </div>
        <div class="col-span-3">
          <Checkbox
            label="Sticker on bike?"
            name="stickerOnBike"
            activeClass="ring-primary-500 bg-primary-500"
            v-model="stickerOnBike"
            :error="stickerOnBikeError"/>
          <ErrorMessage name="stickerOnBike" :error="stickerOnBikeError" class="text-danger-500"/>
        </div>
      </div>
      <!-- The whole column is the scroll area: bounded height + overflow, so many
           matches scroll within it instead of stretching the page. The cards stay as
           direct grid children — the context BikeOverviewCard's h-full layout expects. -->
      <div class="col-span-full md:col-span-1 2xl:col-span-2 grid grid-cols-12 gap-5 max-h-[70vh] overflow-y-auto pr-1 custom-scrollbar">
        <div v-if="bikeSuggestions.length > 0" class="col-span-full">
          <h5 class="text-base text-slate-800 dark:text-slate-300 mb-2">{{ selectionHeading() }}</h5>
        </div>

        <!-- One selectable detail card per matched bike (replaces the old text radios).
             The v-for renders nothing when there are no matches, so no empty placeholder. -->
        <div
            v-for="bike in bikeSuggestions"
            :key="bike.id"
            role="radio"
            tabindex="0"
            :aria-checked="String(matchWithBikeId) === String(bike.id)"
            :class="[
              'col-span-full 2xl:col-span-6 overflow-hidden rounded-lg cursor-pointer transition border-2',
              String(matchWithBikeId) === String(bike.id)
                ? 'border-primary-500'
                : 'border-transparent hover:border-slate-300 dark:hover:border-slate-600'
            ]"
            @click="selectBike(bike.id)"
            @keydown.enter="selectBike(bike.id)"
            @keydown.space.prevent="selectBike(bike.id)">
          <BikeOverviewCard
            :bike="bike"
            :bike-search="{
                            make: make,
                            model: model,
                            decals: decals,
                            colours: colours,
                            serialNumber: serialNumber
                          }"
            no-title/>
        </div>

        <!-- "Create a new bike" — always an option, even when candidates are shown above. -->
        <div
            class="col-span-full"
            role="radio"
            tabindex="0"
            :aria-checked="matchWithBikeId === 'new'"
            :class="[
              'rounded-lg cursor-pointer transition border border-dashed',
              matchWithBikeId === 'new'
                ? 'border-success-500 ring-1 ring-success-500'
                : 'border-slate-300 dark:border-slate-600 hover:border-slate-400 dark:hover:border-slate-500'
            ]"
            @click="selectNewBike()"
            @keydown.enter="selectNewBike()"
            @keydown.space.prevent="selectNewBike()">
          <div class="px-4 py-6 text-center text-base font-medium text-slate-700 dark:text-slate-200">
            Create a new bike
          </div>
        </div>

        <div class="col-span-full">
          <ErrorMessage name="matchWithBikeId" :error="matchWithBikeIdError" class="text-danger-500"/>
        </div>
      </div>
      <div class="col-span-full">
        <FormStepNavigation
          :processing-submit="processingSubmit"
          :goBack="goBack"/>
      </div>
    </div>
  </form>
</template>

<style scoped lang="scss">
/* The app's thin slate scrollbar (matches the chat view / aiReplies custom-scrollbar). */
.custom-scrollbar {
  scrollbar-width: thin;
  scrollbar-color: #64748b transparent;
}

.custom-scrollbar::-webkit-scrollbar {
  width: 8px;
}

.custom-scrollbar::-webkit-scrollbar-track {
  background: transparent;
}

.custom-scrollbar::-webkit-scrollbar-thumb {
  background-color: #64748b;
  border-radius: 999px;
}

.custom-scrollbar::-webkit-scrollbar-thumb:hover {
  background-color: #475569;
}
</style>
