// The example policies shipped in examples/policies/, bundled at build time (one source of truth).
import transfer from '../../examples/policies/transfer-v1.json';
import dataAccess from '../../examples/policies/data-access-v1.json';
import deploy from '../../examples/policies/deploy-v1.json';
import readSmall from '../../examples/policies/read-small-v1.json';
import absence from '../../examples/policies/absence-v1.json';
import type { Json } from './util';

export interface Example { id: string; title: string; summary: string; ir: Json }
export const EXAMPLES: Example[] = [
  { id: 'transfer-v1', title: 'Agent funds transfer', summary: 'Per-transfer and 24-hour limits, verified recipient, approval above a threshold, freeze and risk rules.', ir: transfer as Json },
  { id: 'deploy-v1', title: 'Production deploy', summary: 'Review before build, at most 3 deploys per hour, release approval for production, change freeze.', ir: deploy as Json },
  { id: 'data-access-v1', title: 'Sensitive data and tool access', summary: 'Role and classification gate data reads; confidential data needs a declared purpose and a bound approval.', ir: dataAccess as Json },
  { id: 'read-small-v1', title: 'Small read policy', summary: 'Members may read up to level 2. The smallest policy, good for learning the format.', ir: readSmall as Json },
  { id: 'absence-v1', title: 'Optional fields', summary: 'Shows exactly how comparisons behave when an optional value is missing.', ir: absence as Json },
];
export const exampleById = (id: string) => EXAMPLES.find((e) => e.id === id);
