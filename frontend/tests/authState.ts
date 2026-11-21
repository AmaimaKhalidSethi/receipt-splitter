/** Mutable fake auth state used by the mocked Supabase client (see tests/setup.ts). */
export const authState: { configured: boolean; session: { access_token: string; user: { email: string } } | null } = {
  configured: true,
  session: null,
};
export const signIn = (): void => {
  authState.session = { access_token: "test-token", user: { email: "amaima@example.test" } };
};
