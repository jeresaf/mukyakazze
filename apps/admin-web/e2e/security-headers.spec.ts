import {test,expect} from '@playwright/test';

test('admin shell and API expose defensive response headers',async({page})=>{
 const response=await page.goto('/');
 expect(response?.status()).toBe(200);
 const csp=response?.headers()['content-security-policy']||'';
 expect(csp).toContain("script-src 'self';");
 expect(csp).toContain("object-src 'none'");
 expect(csp).toContain("frame-ancestors 'none'");
 expect(response?.headers()['x-content-type-options']).toBe('nosniff');
 await expect(page.getByRole('heading',{name:'Welcome back'})).toBeVisible();
 const session=await page.request.get('/api/v1/admin/auth/session/');
 expect(session.status()).toBe(200);
 expect(session.headers()['cache-control']).toContain('no-store');
 const denied=await page.request.get('/api/v1/admin/users/');
 expect(denied.status()).toBe(403);
 expect(denied.headers()['cache-control']).toContain('no-store');
});
