// @vitest-environment jsdom
import '@testing-library/jest-dom/vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App'

function jsonResponse(body: unknown, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  }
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
      throw new Error(`Unexpected fetch URL: ${url}`)
    })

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
})
