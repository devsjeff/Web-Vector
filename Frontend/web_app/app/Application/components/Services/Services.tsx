"use client";

import { useState } from "react";
import style from "./Services.module.css";
import { services, type ServiceId } from "../../config/services";
import Whatsapp from "../../updates/services/whatsapp/Whatsapp";
import waStyle from "../../updates/services/whatsapp/Whatsapp.module.css";
import WorkflowAutomations from "../../updates/services/workflows/WorkflowAutomations";
import VectorMemoryExplorer from "../../updates/services/whatsapp/Memory/VectorMemoryExplorer";

function ServiceContent({ serviceId }: { serviceId: ServiceId }) {
  const service = services.find((item) => item.id === serviceId);
  if (!service) return null;

  if (serviceId === "whatsapp") {
    return <Whatsapp />;
  }

  if (serviceId === "workflows") {
    return <WorkflowAutomations />;
  }

  if (serviceId === "vector_memory") {
    return (
      <div className={waStyle.root}>
        <VectorMemoryExplorer />
      </div>
    );
  }

  return null; // services marked "soon" are not selectable, so there is nothing to show
}

export default function Services() {
  const [selectedService, setSelectedService] = useState<ServiceId>("whatsapp");
  const selected = services.find((service) => service.id === selectedService) || services[0];

  return (
    <div className={style.wrapper}>
      <div className={style.layout}>
        <aside className={style.sidebar} aria-label="Services">
          <div className={style.sidebarHeader}>
            <h2 className={style.sidebarTitle}>Automation Suites</h2>
            <p className={style.sidebarSubTitle}>Pick what to manage</p>
          </div>

          <div className={style.serviceList}>
            {services
              .filter((service) => service.status === "live")
              .map((service) => (
                <button
                  key={service.id}
                  type="button"
                  data-service={service.id}
                  className={`${style.serviceButton} ${selectedService === service.id ? style.serviceButtonActive : ""}`}
                  onClick={() => setSelectedService(service.id)}
                  aria-pressed={selectedService === service.id}
                >
                  <span className={style.serviceIcon}>{service.shortName}</span>
                  <span className={style.serviceName}>{service.name}</span>
                </button>
              ))}
          </div>

          <details className={style.soon}>
            <summary>Coming soon ({services.filter((service) => service.status === "soon").length})</summary>
            <ul>
              {services
                .filter((service) => service.status === "soon")
                .map((service) => (
                  <li key={service.id} title={service.description}>
                    <span className={style.serviceIcon}>{service.shortName}</span>
                    <span className={style.serviceName}>{service.name}</span>
                  </li>
                ))}
            </ul>
          </details>
        </aside>

        <section className={style.workspace} aria-live="polite">
          <ServiceContent serviceId={selected.id} />
        </section>
      </div>
    </div>
  );
}
