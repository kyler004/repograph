import React from 'react';
import { useInvoices } from '@/hooks/useInvoices';
import { InvoiceDetail } from '@/components/InvoiceDetail';
import { formatCurrency } from '@/utils/format';

export function InvoiceList() {
  const { invoices, submitNewInvoice, settleInvoice } = useInvoices();

  return (
    <section>
      <h2>Invoices ({invoices.length})</h2>
      <button onClick={() => submitNewInvoice('cust_1', 2500)}>New Invoice</button>
      <ul>
        {invoices.map((inv) => (
          <li key={inv.id}>
            <span>{formatCurrency(inv.total_cents)}</span>
            <button onClick={() => settleInvoice(inv.id, 'tok_visa_4242')}>Pay</button>
            <InvoiceDetail invoiceId={inv.id} customerId={inv.customer_id} />
          </li>
        ))}
      </ul>
    </section>
  );
}
