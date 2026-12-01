import {mkdir, writeFile} from 'node:fs/promises';
import type {FullResult, Reporter, TestCase, TestResult} from '@playwright/test/reporter';

export default class StaffEvidence implements Reporter {
  private cases: unknown[] = [];

  onTestEnd(test: TestCase, result: TestResult) {
    this.cases.push({
      title: test.title,
      project: test.parent.project()?.name,
      status: result.status,
      durationMs: result.duration,
      accessibility: result.attachments
        .filter(report => report.name.startsWith('axe ') && report.contentType === 'application/json' && report.body)
        .map(report => JSON.parse(report.body!.toString('utf8'))),
      diagnostics: result.attachments
        .filter(report => report.name === 'recurrence diagnostics' && report.contentType === 'application/json' && report.body)
        .map(report => JSON.parse(report.body!.toString('utf8'))),
    });
  }

  async onEnd(result: FullResult) {
    await mkdir('test-results', {recursive: true});
    await writeFile('test-results/phase07e-results.json',
      JSON.stringify({status: result.status, cases: this.cases}, null, 2) + '\n');
  }
}
