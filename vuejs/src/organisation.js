// Per-org capability flags, resolved from the build-time org id
// (VITE_RESOURCES_SUB_DIR). This codebase serves several workshops, each built
// from the same source with its own env, so org-specific capability — features
// that only some workshops run — is decided here once, instead of being
// hardcoded inside each view. Views import these so the same component can
// show or hide a feature depending on which org's build it is.
//
// Only becycle currently offers third-party sign-in and the AI assistant, so
// both resolve to true for becycle and false for every other org (e.g.
// belfastcyclecoop), which hides the related UI. When another org opts in to a
// feature, add its org id to that line.
const ORG = import.meta.env.VITE_RESOURCES_SUB_DIR;

const ORGS_WITH_THIRD_PARTY_LOGIN = ['becycle'];
const ORGS_WITH_AI = ['becycle'];

export const HAS_THIRD_PARTY_LOGIN = ORGS_WITH_THIRD_PARTY_LOGIN.includes(ORG);
export const HAS_AI = ORGS_WITH_AI.includes(ORG);
