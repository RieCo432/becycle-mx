// Org-aware content loader.
//
// This codebase serves more than one workshop (becycle-mx, belfastcyclecoop-mx),
// each built separately with its own env. Org-specific content lives in a
// subfolder named after the org's `VITE_RESOURCES_SUB_DIR` (e.g.
// `content/becycle/`, `content/belfastcyclecoop/`); this module bundles every
// org's files and picks the one matching the current build's org at load time,
// so the shared views render the correct set without any per-org code.
const ORG = import.meta.env.VITE_RESOURCES_SUB_DIR;

const communityFiles = import.meta.glob('./*/community-privacy-policy.md', {
  query: '?raw',
  import: 'default',
  eager: true,
});

const volunteerFiles = import.meta.glob('./*/volunteer-privacy-policy.md', {
  query: '?raw',
  import: 'default',
  eager: true,
});

function pick(files) {
  const match = Object.entries(files).find(([path]) => path.includes(`/${ORG}/`));
  return match ? match[1] : '';
}

export const communityPrivacyPolicy = pick(communityFiles);
export const volunteerPrivacyPolicy = pick(volunteerFiles);
