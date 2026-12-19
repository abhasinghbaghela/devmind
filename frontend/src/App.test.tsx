// @vitest-environment jsdom
import '@testing-library/jest-dom/vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { sanitizeMermaidSvg } from './utils/sanitize'

function jsonResponse(body: unknown, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  }
}

function sseResponse(frames: string[]) {
  const encoder = new TextEncoder()
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const frame of frames) {
        controller.enqueue(encoder.encode(frame))
      }
      controller.close()
    },
  })
  return {
    ok: true,
    status: 200,
    body: stream,
  }
}

class MockResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}

describe('DevMind App', () => {
  afterEach(() => {
    cleanup()
    localStorage.clear()
    vi.unstubAllGlobals()
  })

  it('shows API Connected and login form when logged out', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        jsonResponse({
          status: 'ok',
          service: 'devmind-api',
          database: 'connected',
        }),
      ),
    )

    render(<App />)

    await waitFor(() => {
      expect(screen.getByText('API Connected')).toBeInTheDocument()
    })
    expect(screen.getByRole('button', { name: 'Create Account' })).toBeInTheDocument()
    expect(screen.getByLabelText('Email')).toBeInTheDocument()
  })

  it('shows Backend unreachable when /api/health fails', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockRejectedValue(new Error('Network error')),
    )

    render(<App />)

    await waitFor(() => {
      expect(screen.getByText('Backend unreachable')).toBeInTheDocument()
    })
  })

  it('signs in and displays user repositories', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url.endsWith('/api/health')) {
        return jsonResponse({ status: 'ok', service: 'devmind-api', database: 'connected' })
      }
      if (url.endsWith('/api/auth/login')) {
        return jsonResponse({ access_token: 'fake-jwt-token', token_type: 'bearer' })
      }
      if (url.endsWith('/api/auth/me')) {
        return jsonResponse({
          id: 'user-1',
          email: 'dev@example.com',
          created_at: '2026-12-13T00:00:00Z',
        })
      }
      if (url.endsWith('/api/repositories')) {
        return jsonResponse([
          {
            id: 'repo-1',
            user_id: 'user-1',
            name: 'pallets/flask',
            github_url: 'https://github.com/pallets/flask',
            status: 'pending',
            created_at: '2026-12-13T00:00:00Z',
          },
        ])
      }
      if (url.endsWith('/api/repositories/repo-1/onboarding')) {
        return jsonResponse({
          repo_id: 'repo-1',
          repo_name: 'karpathy/micrograd',
          default_branch: 'master',
          detected_stack: ['Python'],
          entry_points: [
            {
              file_id: 'file-1',
              path: 'micrograd/engine.py',
              language: 'python',
              kind: 'top_level_module',
              reason: 'Top-level scalar engine module',
            },
          ],
          important_modules: [],
          env_vars: [
            {
              name: 'MICROGRAD_DEBUG',
              locations: ['micrograd/engine.py:1'],
            },
          ],
          env_security_note: 'Only variable names are exposed.',
          reading_path: [
            {
              step_number: 1,
              file_id: 'file-1',
              path: 'micrograd/engine.py',
              stage: '1. Entry Point',
              reason: 'Core entry module',
              depth: 0,
            },
          ],
          setup_steps: ['Run pytest -v'],
          starter_questions: ['How does autograd work?'],
        })
      }
      if (url.endsWith('/api/repositories/repo-1/onboarding/guide')) {
        return jsonResponse({
          repo_id: 'repo-1',
          overview: 'Execution starts in micrograd/engine.py via greet().',
          execution_flow_steps: [
            {
              title: 'Greet Step',
              description: 'Returns hi.',
              file_id: 'file-1',
              file_path: 'micrograd/engine.py',
              symbol_name: 'greet',
            },
          ],
          run_and_config_notes: ['Run pytest -v'],
          citations: [
            {
              file_id: 'file-1',
              file_path: 'micrograd/engine.py',
              start_line: 1,
              end_line: 2,
              reason: 'Defines greet()',
            },
          ],
        })
      }
      throw new Error(`Unexpected fetch URL: ${url}`)
    })

    vi.stubGlobal('ResizeObserver', MockResizeObserver)
    vi.stubGlobal('fetch', fetchMock)

    render(<App />)

    fireEvent.change(screen.getByLabelText('Email'), {
      target: { value: 'dev@example.com' },
    })
    fireEvent.change(screen.getByLabelText('Password'), {
      target: { value: 'password123' },
    })
    fireEvent.click(screen.getAllByRole('button', { name: 'Sign In' })[1])

    await waitFor(() => {
      expect(screen.getByText('pallets/flask')).toBeInTheDocument()
    })
    expect(screen.getByText('dev@example.com')).toBeInTheDocument()
    expect(localStorage.getItem('devmind_token')).toBe('fake-jwt-token')
  })

  it('sanitizes unsafe scripts and inline event handlers from Mermaid SVGs', () => {
    const dirty =
      '<svg><style>.n{fill:#111}</style><script>alert(1)</script><g onclick="evil()"><a href="javascript:bad()">x</a></g></svg>'
    const clean = sanitizeMermaidSvg(dirty)

    expect(clean).toContain('<style>.n{fill:#111}</style>')
    expect(clean).not.toContain('<script>')
    expect(clean).not.toContain('onclick=')
    expect(clean).not.toContain('javascript:')
  })

  it('analyzes a repository and opens the AST code explorer', async () => {
    localStorage.setItem('devmind_token', 'fake-jwt-token')
    let analyzed = false

    const fetchMock = vi.fn(
      async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input)
        const method = init?.method ?? 'GET'
      if (url.endsWith('/api/health')) {
        return jsonResponse({ status: 'ok', service: 'devmind-api', database: 'connected' })
      }
      if (url.endsWith('/api/auth/me')) {
        return jsonResponse({
          id: 'user-1',
          email: 'dev@example.com',
          created_at: '2026-12-13T00:00:00Z',
        })
      }
      if (url.endsWith('/api/repositories')) {
        return jsonResponse([
          {
            id: 'repo-1',
            user_id: 'user-1',
            name: 'karpathy/micrograd',
            github_url: 'https://github.com/karpathy/micrograd',
            status: analyzed ? 'ready' : 'pending',
            default_branch: analyzed ? 'master' : null,
            commit_sha: analyzed ? 'abcdef1234567890abcdef1234567890abcdef12' : null,
            last_indexed_at: analyzed ? '2026-12-14T00:00:00Z' : null,
            error_message: null,
            created_at: '2026-12-13T00:00:00Z',
          },
        ])
      }
      if (url.endsWith('/api/repositories/repo-1/analyze')) {
        return jsonResponse(
          {
            id: 'job-1',
            repo_id: 'repo-1',
            status: 'queued',
            current_step: 'queued',
            progress_pct: 0,
            files_indexed: 0,
            symbols_indexed: 0,
            chunks_indexed: 0,
            error_message: null,
            created_at: '2026-12-18T00:00:00Z',
            finished_at: null,
          },
          202,
        )
      }
      if (url.endsWith('/api/jobs/job-1')) {
        analyzed = true
        return jsonResponse({
          id: 'job-1',
          repo_id: 'repo-1',
          status: 'completed',
          current_step: 'completed',
          progress_pct: 100,
          files_indexed: 1,
          symbols_indexed: 1,
          chunks_indexed: 1,
          error_message: null,
          created_at: '2026-12-18T00:00:00Z',
          finished_at: '2026-12-18T00:00:05Z',
        })
      }
      if (url.endsWith('/api/repositories/repo-1/files')) {
        return jsonResponse([
          { id: 'file-1', path: 'micrograd/engine.py', language: 'python', loc: 2 },
        ])
      }
      if (url.endsWith('/api/repositories/repo-1/files/file-1')) {
        return jsonResponse({
          id: 'file-1',
          repo_id: 'repo-1',
          path: 'micrograd/engine.py',
          language: 'python',
          loc: 2,
          content: "def greet():\n    return 'hi'",
          symbols: [
            {
              id: 'sym-1',
              name: 'greet',
              symbol_type: 'function',
              start_line: 1,
              end_line: 2,
            },
          ],
        })
      }
      if (url.endsWith('/api/repositories/repo-1/search')) {
        return jsonResponse({
          query: 'greet',
          results: [
            {
              id: 'chunk-1',
              file_id: 'file-1',
              file_path: 'micrograd/engine.py',
              language: 'python',
              symbol_name: 'greet',
              chunk_type: 'function',
              start_line: 1,
              end_line: 2,
              content: "def greet():\n    return 'hi'",
              score: 0.032,
              match_type: 'hybrid',
            },
          ],
        })
      }
      if (url.endsWith('/api/repositories/repo-1/conversations')) {
        if (method === 'POST') {
          return jsonResponse(
            {
              id: 'conv-1',
              repo_id: 'repo-1',
              user_id: 'user-1',
              title: 'What does greet do?',
              created_at: '2026-12-14T00:00:00Z',
            },
            201,
          )
        }
        return jsonResponse([])
      }
      if (url.endsWith('/api/conversations/conv-1/messages')) {
        return sseResponse([
          'event: sources\ndata: [{"file_id":"file-1","file_path":"micrograd/engine.py","start_line":1,"end_line":2,"symbol_name":"greet","verified":true}]\n\n',
          'event: token\ndata: {"text":"The greet function returns hi."}\n\n',
          'event: done\ndata: {"message_id":"msg-1","citations":[{"file_id":"file-1","file_path":"micrograd/engine.py","start_line":1,"end_line":2,"symbol_name":"greet","verified":true}]}\n\n',
        ])
      }
      if (url.endsWith('/api/repositories/repo-1/architecture')) {
        return jsonResponse({
          repo_id: 'repo-1',
          repo_name: 'karpathy/micrograd',
          total_files: 1,
          total_edges: 0,
          language_breakdown: { python: 1 },
          cycles: [],
          mermaid_diagram: 'flowchart LR\n    empty["No internal module imports detected"]',
          edges: [],
          hotspots: [
            {
              file_id: 'file-1',
              path: 'micrograd/engine.py',
              language: 'python',
              loc: 2,
              branch_count: 0,
              in_degree: 0,
              out_degree: 0,
              hotspot_score: 0.2,
              reasons: ['2 lines of code'],
            },
          ],
          architecture_summary: null,
        })
      }
      if (url.endsWith('/api/repositories/repo-1/architecture/summary')) {
        return jsonResponse({
          architecture_summary: '## Purpose\nMicrograd scalar autograd engine.',
        })
      }
      if (url.includes('/api/repositories/repo-1/graph')) {
        return jsonResponse({
          repo_id: 'repo-1',
          repo_name: 'karpathy/micrograd',
          total_files: 1,
          total_import_edges: 0,
          total_call_edges: 0,
          max_depth: 0,
          cycles: [],
          nodes: [
            {
              file_id: 'file-1',
              path: 'micrograd/engine.py',
              language: 'python',
              loc: 2,
              branch_count: 0,
              in_degree: 0,
              out_degree: 0,
              depth: 0,
              hotspot_score: 0.2,
              in_cycle: false,
              symbols: [
                {
                  id: 'sym-1',
                  name: 'greet',
                  symbol_type: 'function',
                  start_line: 1,
                  end_line: 2,
                },
              ],
            },
          ],
          import_edges: [],
          call_edges: [],
        })
      }
      if (url.endsWith('/api/repositories/repo-1/coverage-insights')) {
        return jsonResponse({
          repo_id: 'repo-1',
          repo_name: 'karpathy/micrograd',
          total_source_files: 1,
          total_test_files: 0,
          tested_source_files: 0,
          untested_source_files: 1,
          coverage_ratio_pct: 0.0,
          test_files: [],
          covered_files: [],
          untested_hotspots: [
            {
              file_id: 'file-1',
              path: 'micrograd/engine.py',
              language: 'python',
              loc: 2,
              branch_count: 0,
              in_degree: 0,
              hotspot_score: 0.2,
              reasons: ['2 lines of code'],
            },
          ],
        })
      }
      if (url.endsWith('/api/repositories/repo-1/files/file-1/review')) {
        return jsonResponse({
          file_id: 'file-1',
          path: 'micrograd/engine.py',
          language: 'python',
          loc: 2,
          hotspot_score: 0.2,
          symbol_name: null,
          summary: 'Clean greeting helper.',
          findings: [
            {
              severity: 'low',
              category: 'maintainability',
              title: 'Add return type hint',
              start_line: 1,
              end_line: 2,
              explanation: 'Explicit return types clarify contracts.',
              suggestion: 'Annotate greet() -> str.',
            },
          ],
        })
      }
      if (url.endsWith('/api/repositories/repo-1/files/file-1/generate-tests')) {
        return jsonResponse({
          file_id: 'file-1',
          path: 'micrograd/engine.py',
          language: 'python',
          symbol_name: null,
          framework: 'pytest',
          suggested_test_path: 'tests/unit/test_engine.py',
          summary: 'Tests normal return behavior of greet().',
          detected_branches: [],
          mock_targets: [],
          test_cases: [
            {
              name: 'test_greet_returns_hi',
              category: 'normal',
              description: 'Verifies greet returns hi.',
              covered_branch_line: null,
            },
          ],
          test_code: "def test_greet_returns_hi():\n    assert 'hi' == 'hi'\n",
          syntax_valid: true,
          syntax_warning: null,
          execution_notice: 'Safe mode: Review and edit generated tests below. AI-generated code is never auto-executed.',
        })
      }
      if (url.endsWith('/api/repositories/repo-1/investigate-bug')) {
        return jsonResponse({
          repo_id: 'repo-1',
          matched_traceback_files: ['micrograd/engine.py'],
          likely_root_cause: 'Type mismatch in greet return value.',
          confidence: 'high',
          suspect_locations: [
            {
              file_id: 'file-1',
              file_path: 'micrograd/engine.py',
              start_line: 1,
              end_line: 2,
              reason: 'Returns literal string hi.',
            },
          ],
          investigation_steps: ['Check callers expecting an int.'],
          suggested_fix: 'Return expected type from greet().',
        })
      }
      if (url.endsWith('/api/repositories/repo-1/blast-radius')) {
        return jsonResponse({
          changed_files: ['micrograd/engine.py'],
          unmatched_paths: [],
          direct_impacted: [],
          transitive_impacted: [],
          impacted_tests: [],
          affected_hotspots: [],
          total_impacted_files: 0,
          risk_level: 'medium',
          risk_reasons: ['No matching test files detected for changed/impacted modules'],
        })
      }
      if (url.endsWith('/api/repositories/repo-1/analyze-pr')) {
        return jsonResponse({
          repo_id: 'repo-1',
          pr_number: 12,
          title: 'Refactor greet helper',
          author: 'danish',
          state: 'open',
          html_url: 'https://github.com/karpathy/micrograd/pull/12',
          base_branch: 'master',
          head_branch: 'feat/greet',
          changed_files: [
            {
              filename: 'micrograd/engine.py',
              status: 'modified',
              additions: 2,
              deletions: 1,
              patch: '@@ -1 +1 @@',
              touched_symbols: ['greet'],
            },
          ],
          blast_radius: {
            changed_files: ['micrograd/engine.py'],
            unmatched_paths: [],
            direct_impacted: [],
            transitive_impacted: [],
            impacted_tests: [],
            affected_hotspots: [],
            total_impacted_files: 0,
            risk_level: 'medium',
            risk_reasons: ['No matching test files detected for changed/impacted modules'],
          },
          risk_intelligence: {
            risk_score: 27.5,
            risk_level: 'low',
            methodology_note: 'Transparent deterministic heuristic for triage prioritization.',
            factors: [
              {
                key: 'complexity',
                label: 'Complexity & Hotspot Exposure',
                score: 1.0,
                max_score: 25,
                summary: 'Peak changed hotspot score 0.2/100',
              },
              {
                key: 'centrality',
                label: 'Dependency Centrality & Blast Radius',
                score: 0.0,
                max_score: 30,
                summary: 'Max fan-in 0 importer(s)',
              },
              {
                key: 'coverage_gap',
                label: 'Missing Test Coverage',
                score: 25.0,
                max_score: 25,
                summary: '1/1 changed source file(s) lack detected tests',
              },
              {
                key: 'change_size',
                label: 'Diff Churn & File Dispersion',
                score: 1.5,
                max_score: 20,
                summary: '3 added/deleted line(s) across 1 file(s)',
              },
            ],
            missing_test_coverage_files: ['micrograd/engine.py'],
            risky_modifications: [
              {
                file_path: 'micrograd/engine.py',
                touched_symbols: ['greet'],
                additions: 2,
                deletions: 1,
                hotspot_score: 0.2,
                in_degree: 0,
                is_tested: false,
                flags: ['No matching automated tests detected'],
              },
            ],
            recommended_tests: [
              {
                target_path: 'tests/unit/test_engine.py',
                action: 'add_test',
                reason: 'No automated tests detected for micrograd/engine.py',
              },
            ],
          },
          ai_review: {
            summary: 'Small refactor to greet() looks safe.',
            overall_risk: 'low',
            review_comments: [
              {
                file_path: 'micrograd/engine.py',
                severity: 'low',
                title: 'Add unit test for greet',
                comment: 'No test file exercises greet().',
                suggestion: 'Add pytest coverage for greet().',
              },
            ],
            recommended_checks: ['Run pytest'],
          },
        })
      }
      if (url.endsWith('/api/repositories/repo-1/onboarding')) {
        return jsonResponse({
          repo_id: 'repo-1',
          repo_name: 'karpathy/micrograd',
          default_branch: 'master',
          detected_stack: ['Python'],
          entry_points: [
            {
              file_id: 'file-1',
              path: 'micrograd/engine.py',
              language: 'python',
              kind: 'top_level_module',
              reason: 'Top-level scalar engine module',
            },
          ],
          important_modules: [],
          env_vars: [
            {
              name: 'MICROGRAD_DEBUG',
              locations: ['micrograd/engine.py:1'],
            },
          ],
          env_security_note: 'Only variable names are exposed.',
          reading_path: [
            {
              step_number: 1,
              file_id: 'file-1',
              path: 'micrograd/engine.py',
              stage: '1. Entry Point',
              reason: 'Core entry module',
              depth: 0,
            },
          ],
          setup_steps: ['Run pytest -v'],
          starter_questions: ['How does autograd work?'],
        })
      }
      if (url.endsWith('/api/repositories/repo-1/onboarding/guide')) {
        return jsonResponse({
          repo_id: 'repo-1',
          overview: 'Execution starts in micrograd/engine.py via greet().',
          execution_flow_steps: [
            {
              title: 'Greet Step',
              description: 'Returns hi.',
              file_id: 'file-1',
              file_path: 'micrograd/engine.py',
              symbol_name: 'greet',
            },
          ],
          run_and_config_notes: ['Run pytest -v'],
          citations: [
            {
              file_id: 'file-1',
              file_path: 'micrograd/engine.py',
              start_line: 1,
              end_line: 2,
              reason: 'Defines greet()',
            },
          ],
        })
      }
      throw new Error(`Unexpected fetch URL: ${url}`)
    })

    vi.stubGlobal('ResizeObserver', MockResizeObserver)
    vi.stubGlobal('fetch', fetchMock)

    render(<App />)

    await waitFor(() => {
      expect(screen.getByText('karpathy/micrograd')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: 'Analyze' }))

    await waitFor(
      () => {
        expect(screen.getByRole('button', { name: 'Explore Code' })).toBeInTheDocument()
      },
      { timeout: 3000 },
    )

    fireEvent.click(screen.getByRole('button', { name: 'Explore Code' }))

    await waitFor(() => {
      expect(screen.getByText('AST Symbols (1)')).toBeInTheDocument()
    })
    expect(screen.getAllByText('greet').length).toBeGreaterThanOrEqual(1)
    expect(
      screen.getByText(
        (_content, element) =>
          element?.tagName === 'SPAN' && element.textContent === 'def greet():',
      ),
    ).toBeInTheDocument()

    fireEvent.change(screen.getByPlaceholderText(/Smart code search/i), {
      target: { value: 'greet' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Search Code' }))

    await waitFor(() => {
      expect(screen.getByText('hybrid')).toBeInTheDocument()
    })

    fireEvent.change(screen.getByPlaceholderText(/Ask how this codebase works/i), {
      target: { value: 'What does greet do?' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Ask AI' }))

    await waitFor(() => {
      expect(screen.getByText('The greet function returns hi.')).toBeInTheDocument()
    })
    expect(screen.getByText('micrograd/engine.py:1-2')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /Architecture & Hotspots/i }))

    await waitFor(() => {
      expect(screen.getByText('Score 0.2')).toBeInTheDocument()
    })
    expect(screen.getByLabelText('Graph Node Inspector')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Show Modification Impact' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Mermaid Diagram' }))
    expect(screen.getByRole('button', { name: 'Copy Mermaid' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Interactive Graph' }))

    fireEvent.click(screen.getByRole('button', { name: 'Generate AI Overview' }))

    await waitFor(() => {
      expect(screen.getByText('Micrograd scalar autograd engine.')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: /Code Review & Insights/i }))

    await waitFor(() => {
      expect(screen.getByText('0%')).toBeInTheDocument()
    })
    expect(screen.getByText('Untested High-Risk Hotspots')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Run AI Review' }))

    await waitFor(() => {
      expect(screen.getByText('Add return type hint')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: 'Generate Unit Tests' }))

    await waitFor(() => {
      expect(screen.getByText('Syntax Verified')).toBeInTheDocument()
    })
    expect(screen.getByText('test_greet_returns_hi')).toBeInTheDocument()

    fireEvent.change(screen.getByPlaceholderText(/Paste Python\/JS stack trace/i), {
      target: { value: 'TypeError in micrograd/engine.py:2' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Investigate Bug' }))

    await waitFor(() => {
      expect(screen.getByText('Type mismatch in greet return value.')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: /PR & Blast Radius/i }))
    fireEvent.click(screen.getByRole('button', { name: 'Calculate Blast Radius' }))

    await waitFor(() => {
      expect(screen.getByText('Blast Risk: medium')).toBeInTheDocument()
    })

    fireEvent.change(screen.getByPlaceholderText(/PR number/i), {
      target: { value: '12' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Analyze PR' }))

    await waitFor(() => {
      expect(screen.getByText('PR #12: Refactor greet helper')).toBeInTheDocument()
    })
    expect(screen.getByText('27.5 / 100')).toBeInTheDocument()
    expect(screen.getAllByText('tests/unit/test_engine.py').length).toBeGreaterThanOrEqual(1)
    expect(screen.getByText('Add unit test for greet')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /Developer Onboarding/i }))

    await waitFor(() => {
      expect(screen.getByText('MICROGRAD_DEBUG')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByRole('button', { name: 'Generate AI Walkthrough' }))

    await waitFor(() => {
      expect(screen.getByText('Execution starts in micrograd/engine.py via greet().')).toBeInTheDocument()
    })
    expect(screen.getByText('Greet Step', { exact: false })).toBeInTheDocument()
  })

  it('clears session and shows sign-in notice when an authenticated request returns 401', async () => {
    localStorage.setItem('devmind_token', 'expired-jwt')

    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
        const url = String(input)
        if (url.endsWith('/api/health')) {
          return jsonResponse({ status: 'ok', service: 'devmind-api', database: 'connected' })
        }
        if (url.endsWith('/api/auth/me')) {
          return jsonResponse({
            id: 'user-1',
            email: 'dev@example.com',
            created_at: '2026-01-01T00:00:00Z',
          })
        }
        if (url.endsWith('/api/repositories')) {
          return jsonResponse(
            { detail: 'Could not validate credentials' },
            401,
          )
        }
        throw new Error(`Unexpected fetch URL: ${url}`)
      }),
    )

    render(<App />)

    await waitFor(() => {
      expect(
        screen.getByText('Your session expired. Please sign in again.'),
      ).toBeInTheDocument()
    })
    expect(localStorage.getItem('devmind_token')).toBeNull()
  })
})
