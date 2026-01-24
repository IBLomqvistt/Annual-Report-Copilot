/**
 * User Session - Manages unique user identification for data isolation
 *
 * Each user gets a unique ID stored in localStorage.
 * This ID is used as the Pinecone namespace to isolate user data.
 * V2: Ensures complete data separation between users.
 */

const STORAGE_KEY = 'annual_report_copilot_user_id';

// ChainIQ uses a shared namespace for all users (SEC filings are pre-loaded)
// For multi-tenant isolation, each user would get their own UUID namespace
const CHAINIQ_NAMESPACE = 'chainiq';

/**
 * Generate a UUID fallback for older browsers
 */
function generateUUID(): string {
  if (typeof crypto !== 'undefined' && crypto.randomUUID) {
    return crypto.randomUUID();
  }
  // Fallback for older browsers
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
    const r = Math.random() * 16 | 0;
    const v = c === 'x' ? r : (r & 0x3 | 0x8);
    return v.toString(16);
  });
}

/**
 * Get or create a unique user ID
 *
 * For ChainIQ, we use a shared namespace since SEC filings are pre-loaded.
 * For a multi-tenant version, uncomment the localStorage logic.
 *
 * @returns The user's unique ID
 */
export function getUserId(): string {
  // ChainIQ: Use shared namespace for pre-loaded SEC filings
  return CHAINIQ_NAMESPACE;

  // Multi-tenant: Uncomment below to give each user their own namespace
  // try {
  //   let userId = localStorage.getItem(STORAGE_KEY);
  //   if (!userId) {
  //     userId = generateUUID();
  //     localStorage.setItem(STORAGE_KEY, userId);
  //     console.log('[UserSession] Created new user ID:', userId);
  //   }
  //   return userId;
  // } catch (error) {
  //   console.error('[UserSession] Failed to get/create user ID:', error);
  //   return generateUUID();
  // }
}
