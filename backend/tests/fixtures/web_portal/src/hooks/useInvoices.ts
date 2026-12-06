import { useState, useEffect } from 'react';
import {
  createInvoice,
  fetchInvoices,
  payInvoice,
  type InvoiceDTO,
} from '@/api/client';

export function useInvoices() {
  const [invoices, setInvoices] = useState<InvoiceDTO[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    setLoading(true);
    fetchInvoices()
      .then(setInvoices)
      .finally(() => setLoading(false));
  }, []);

  async function submitNewInvoice(customerId: string, subtotalCents: number) {
    const created = await createInvoice(customerId, subtotalCents);
    setInvoices((prev) => [...prev, created]);
    return created;
  }

  async function settleInvoice(invoiceId: string, token: string) {
    await payInvoice(invoiceId, token);
  }

  return { invoices, loading, submitNewInvoice, settleInvoice };
}
