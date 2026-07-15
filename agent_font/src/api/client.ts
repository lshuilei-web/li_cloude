import axios, { type AxiosError } from 'axios'

export class ApiError extends Error {
  status?: number

  constructor(message: string, status?: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

function extractErrorMessage(error: AxiosError): string {
  const data = error.response?.data as { detail?: string | { msg: string }[] } | undefined
  if (!data?.detail) {
    return error.message || '请求失败'
  }
  if (typeof data.detail === 'string') {
    return data.detail
  }
  return data.detail.map((item) => item.msg).join('; ')
}

export const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api',
  timeout: 120_000,
})

apiClient.interceptors.response.use(
  (response) => response,
  (error: AxiosError) => {
    const message = extractErrorMessage(error)
    return Promise.reject(new ApiError(message, error.response?.status))
  },
)
