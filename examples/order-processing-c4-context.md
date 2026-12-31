<!--
Sample of a diagram artifact the Workbench generates and pushes to your repo,
for the bundled "Order Processing" demo project (`make seed-demo`). This is
exactly the shape of file that lands under your target folder on a push.
-->
# C4 Context

[Open in PlantUML](https://www.plantuml.com/plantuml/uml/)

![C4 Context diagram](https://www.plantuml.com/plantuml/png/)

## Requirements

- The design shall define a person Customer named Customer (Places and tracks orders), and implementation work must provision it as a distinct deployable or conceptual element.
- The architecture shall include a relationship where Customer places orders with the Order Processing Service; this connection must be implemented with appropriate protocols, security, monitoring, and error handling.
- The architecture shall include a relationship where the Order Processing Service authorises payment with the Payment Gateway; this connection must be implemented with appropriate protocols, security, monitoring, and error handling.
- The architecture shall include a relationship where the Order Processing Service reserves stock with the Warehouse System; this connection must be implemented with appropriate protocols, security, monitoring, and error handling.

```plantuml
@startuml
!include <C4/C4_Context>

Person(customer, "Customer", "Places and tracks orders")
System(ops, "Order Processing Service", "Validates orders, charges payment, reserves inventory")
System_Ext(pay, "Payment Gateway", "Authorises and captures payments")
System_Ext(wh, "Warehouse System", "Reserves stock and ships orders")

Rel(customer, ops, "Places order")
Rel(ops, pay, "Authorises payment")
Rel(ops, wh, "Reserves stock & requests shipment")
@enduml
```

---

_Source: generated from [ArchAiTect Workbench](http://localhost:8000/projects/demo-order-processing/)_
