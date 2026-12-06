import React from 'react';
import { fetchCustomer, fetchInvoiceById } from '@/api/client';
import { formatCurrency } from '@/utils/format';

interface InvoiceDetailProps {
  invoiceId: string;
  customerId: string;
}

export const InvoiceDetail: React.FC<InvoiceDetailProps> = ({ invoiceId, customerId }) => {
  const handleInspect = async () => {
    await fetchInvoiceById(invoiceId);
    await fetchCustomer(customerId);
  };

  return (
    <div className="invoice-detail">
      <span>{formatCurrency(4200)}</span>
      <button onClick={handleInspect}>Inspect</button>
    </div>
  );
};
