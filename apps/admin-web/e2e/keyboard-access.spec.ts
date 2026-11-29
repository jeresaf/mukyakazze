import {test,expect} from '@playwright/test';

test('keyboard sign-in at narrow viewport, named landmarks and no horizontal overflow',async({page})=>{
  const email=process.env.E2E_EMAIL,password=process.env.E2E_PASSWORD;
  if(!email||!password)throw Error('Set isolated E2E credentials');
  await page.setViewportSize({width:390,height:844});
  await page.goto('/');
  const emailField=page.getByLabel('Email address');
  const passwordField=page.getByLabel('Password');
  await expect(page.getByRole('heading',{name:'Welcome back'})).toBeVisible();
  await page.keyboard.press('Tab');
  await expect(emailField).toBeFocused();
  await page.keyboard.type(email);
  await page.keyboard.press('Tab');
  await expect(passwordField).toBeFocused();
  await page.keyboard.type(password);
  await page.keyboard.press('Tab');
  await expect(page.getByRole('button',{name:'Sign in'})).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading',{name:'Overview',exact:true})).toBeVisible();
  await expect(page.getByRole('main')).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await page.getByRole('button',{name:'Menu',exact:true}).focus();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('navigation',{name:'Admin navigation'})).toBeVisible();
});
