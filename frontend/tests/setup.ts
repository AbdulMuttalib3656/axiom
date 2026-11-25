import '@testing-library/jest-dom/vitest';
import { setApiBase } from '../src/api/http';

setApiBase(process.env.AXIOM_TEST_BASE as string);
Object.defineProperty(navigator, 'clipboard', { value: { writeText: async () => undefined }, configurable: true });
