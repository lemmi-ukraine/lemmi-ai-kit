namespace Billing;

public class InvoiceService
{
    public int Issued { get; private set; }

    public void IssueInvoice(string orderId)
    {
        Issued += 1;
    }
}
