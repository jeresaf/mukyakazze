import type {Page, TestInfo} from '@playwright/test';
import type {EventWorkspaceTrace} from '../src/eventWorkspaceTrace';

export async function observeRecurrence(page: Page) {
  await page.addInitScript(() => {
    const target = window as typeof window & {__mukRecurrenceEvidence?: unknown[]};
    const records: unknown[] = [];
    target.__mukRecurrenceEvidence = records;
    function record(entry: unknown) {
      if (records.length === 1024) records.shift();
      records.push(entry);
    }
    function snapshot(event: string) {
      const forms = Array.from(document.querySelectorAll('form[id^="repeat-event-"]')).map(form => {
        const headingId = form.getAttribute('aria-labelledby') ?? '';
        const dates = form.querySelector('textarea');
        const hierarchy = [];
        for (let node = form.parentElement; node; node = node.parentElement) {
          hierarchy.push({tag: node.tagName, id: node.id || null});
        }
        return {
          id: form.id, headingId, headingInForm: Array.from(form.querySelectorAll('[id]')).some(node => node.id === headingId),
          dateId: dates?.id, describedBy: dates?.getAttribute('aria-describedby'), hierarchy,
        };
      });
      record({event, forms});
    }
    window.__mukEventWorkspaceTrace = (entry: EventWorkspaceTrace) => {
      record(entry);
      if (entry.event === 'commit' && entry.component === 'events') snapshot('selected DOM at commit');
    };
    document.addEventListener('DOMContentLoaded', () => {
      let previous = '';
      const observer = new MutationObserver(() => {
        const state = [...document.querySelectorAll('form[id^="repeat-event-"]')]
          .map(node => node.id + ':' + node.getAttribute('aria-labelledby')).join('|');
        if (state !== previous) {
          previous = state;
          snapshot('recurrence DOM mutation');
        }
      });
      observer.observe(document.documentElement, {subtree: true, childList: true, attributes: true,
        attributeFilter: ['id', 'aria-labelledby', 'aria-describedby']});
    }, {once: true});
  });
}

export async function attachRecurrenceEvidence(page: Page, info: TestInfo) {
  if (page.isClosed()) return;
  const records = await page.evaluate(() => (window as typeof window & {__mukRecurrenceEvidence?: unknown[]})
    .__mukRecurrenceEvidence ?? []);
  await info.attach('recurrence diagnostics', {body: JSON.stringify(records), contentType: 'application/json'});
}
