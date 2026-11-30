namespace Billing;

public class OrderEventsConsumer
{
    private readonly InvoiceService invoices;

    public OrderEventsConsumer(InvoiceService invoices)
    {
        this.invoices = invoices;
    }

    public void Handle(string orderId)
    {
        invoices.IssueInvoice(orderId);
    }
}
