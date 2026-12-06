import axios from 'axios';

const apiClient = axios.create({
  baseURL: '/api/v1',
});

export interface InvoiceDTO {
  id: string;
  customer_id: string;
  total_cents: number;
  status: string;
}

export async function fetchInvoices(): Promise<InvoiceDTO[]> {
  const res = await apiClient.get<InvoiceDTO[]>('/invoices');
  return res.data;
}

export async function createInvoice(customerId: string, subtotalCents: number): Promise<InvoiceDTO> {
  const res = await apiClient.post<InvoiceDTO>('/invoices', {
    customer_id: customerId,
    subtotal_cents: subtotalCents,
  });
  return res.data;
}

export async function fetchInvoiceById(invoiceId: string): Promise<InvoiceDTO> {
  const res = await apiClient.get<InvoiceDTO>(`/invoices/${invoiceId}`);
  return res.data;
}

export async function payInvoice(invoiceId: string, paymentToken: string): Promise<void> {
  await apiClient.post(`/invoices/${invoiceId}/pay`, { payment_token: paymentToken });
}

export async function fetchCustomer(customerId: string): Promise<{ id: string; tier: string }> {
  const response = await fetch(`/api/v1/customers/${customerId}`);
  return response.json();
}
