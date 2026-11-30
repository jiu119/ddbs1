import { requestData, idempotencyHeaders } from './http'
import type { CampusId, Inventory, Loan, LoanStatus, PageInfo } from '@/types/api'
export const createLoan = (campus: CampusId, data: { reader_id: string; copy_id: string }) => requestData<{ loan: Loan; inventory: Inventory }>({ method: 'POST', url: `/campuses/${campus}/loans`, data, headers: idempotencyHeaders() })
export const getCampusLoans = (campus: CampusId, params: { reader_id?: string; status?: LoanStatus; from?: string; to?: string; page?: number; page_size?: number }) => requestData<{ items: Loan[]; page_info: PageInfo }>({ method: 'GET', url: `/campuses/${campus}/loans`, params })
export const getMyLoans = (params: { status?: LoanStatus; page?: number; page_size?: number }) => requestData<{ items: Loan[]; page_info: PageInfo }>({ method: 'GET', url: '/readers/me/loans', params })
export const returnLoan = (campus: CampusId, loanId: string) => requestData<{ loan: Loan; inventory: Inventory }>({ method: 'POST', url: `/campuses/${campus}/loans/${loanId}/return`, headers: idempotencyHeaders() })
