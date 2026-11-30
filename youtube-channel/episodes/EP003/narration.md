# EP003 narration — The Data Centre That Never Sleeps

Channel: Underneath Everything
Target export: 1280×720, 16:9, H.264 + AAC
Voice: Kokoro-82M, American English Echo (am_echo)
Captions: generated from actual narration timings

## 01 — The cloud has a floor plan

You tap a button. A video starts, a file opens, or an artificial-intelligence model returns an answer. It feels as if the information came from nowhere. But somewhere, a physical machine received your request, moved data, performed calculations and sent a response back across a network.

That machine lives inside a building designed around a difficult promise: computers must keep working while electricity flows in, heat flows out, and networks connect the facility to the rest of the world.

A modern data centre is not simply a room full of computers. It is an engineered system combining servers, storage, networking, power conversion, cooling, monitoring and security. The computing is only one part of the building.

This is the machinery underneath the cloud. To understand why the industry is expanding so quickly, follow the path from the electricity grid to a single server—and then follow the heat back out.

## 02 — Rows of computers, not magic

Inside the data hall, equipment is arranged in cabinets called racks. A rack is a structural frame that holds servers, switches and other hardware in a standardised space. Each server is a computer built to operate continuously, often with redundant fans, power supplies and network connections.

Some machines store files. Others run databases, websites, search systems or artificial-intelligence workloads. Network switches connect them, while storage systems keep information available when a user requests it.

The Open Compute Project's rack designs show how the rack itself can become part of the infrastructure. Power shelves, busbars, chassis and cooling arrangements are designed together rather than treating every server as an isolated box. The exact design varies between operators and generations of equipment.

The important idea is density. A data centre fits a large amount of computing into a controlled building, but every extra server adds power demand, heat and network traffic.

## 03 — The workload becomes heat

A processor changes electrical energy into computation, but the electricity does not disappear. Nearly all the energy consumed by the IT equipment eventually becomes heat that the facility must remove.

This is why a server rack is also a thermal problem. Fans move air through the chassis, heat sinks transfer energy away from chips, and the room's cooling system carries that heat toward heat exchangers or other cooling equipment.

Rack power density matters because the same floor area can contain very different amounts of computing. Uptime Institute's 2025 survey reported wider adoption of racks in the ten-to-thirty-kilowatt range, while very high-density deployments remained less common. That is an industry survey finding, not a specification for every facility.

Artificial-intelligence accelerators can concentrate more electrical load into a smaller space. The result is a design challenge: power delivery, cooling capacity, airflow and maintenance access must all match the hardware.

## 04 — From the grid to the rack

A data centre begins with an electrical connection to the wider grid. Transformers change voltage, switchgear routes and protects circuits, and distribution equipment carries power toward the IT rooms.

Many facilities also use uninterruptible power supplies, or UPS systems. A UPS can bridge a short interruption while backup generation starts or another power path takes over. Battery systems store energy for that transition. The precise arrangement differs by site, and not every data centre uses the same topology.

At rack level, power shelves and distribution units deliver electricity to individual servers. Open Compute Project designs document approaches that integrate power conversion, storage and control into the rack itself.

Every conversion stage has losses. Engineers therefore pay attention not only to whether a facility has enough power, but also to how efficiently that power reaches the equipment that performs the work.

## 05 — Cooling is a second machine

The cooling plant is a system in its own right. Depending on the climate and facility design, it may include chillers, pumps, heat exchangers, cooling towers, dry coolers, air handlers or liquid-cooling equipment.

Traditional air cooling moves conditioned air through server racks and carries hot exhaust back toward cooling equipment. Direct liquid cooling takes heat closer to the processor, often through cold plates attached to high-power components. The warmed coolant then travels to a heat exchanger.

The United States Department of Energy's data-centre design guide describes several cooling approaches, including direct liquid cooling and immersion systems. These are not interchangeable products; each has different engineering, maintenance and operating requirements.

Cooling does not make heat vanish. It moves heat from the electronics to the outside environment. The design question is how to do that reliably while using an acceptable amount of electricity and water.

## 06 — Moving air with precision

Airflow inside a data hall is planned, not left to chance. A common arrangement places the front of one row of racks opposite the front of another. This creates a cold aisle where equipment draws in cooler air. The rear sides face a hot aisle where exhaust air collects.

Containment systems can reduce mixing between the two streams. If hot exhaust leaks back into the intake, cooling equipment may have to work harder and some servers may receive warmer air than intended.

Google's public explanation of its own data-centre design describes hot-and-cold aisle layouts, chilled-water pipes and fan-coil units. It is a useful example of one operator's approach, not a universal blueprint for every data centre.

The airflow path has to be measured and managed. Temperature sensors, fan speeds, room pressure and equipment layout all affect how effectively the building removes heat.

## 07 — Reliability is built in

A service that people use around the clock cannot depend on a single cable, fan or power supply. Data centres are designed with layers of resilience: redundant network paths, spare components, backup power and procedures for maintenance.

Some facilities use separate power paths so that one can support the load while another is serviced. UPS batteries provide a bridge during a transition, while generators can supply power during a longer grid interruption. The design is chosen around the availability target, cost and risk of the workload.

Redundancy is not a guarantee that outages can never happen. Uptime Institute's 2025 survey found that impactful outages are becoming less frequent, but one in ten still caused serious or severe disruption among the reported incidents.

Reliability therefore depends on more than hardware. Operators test systems, monitor conditions, maintain equipment and plan how services will behave when a component fails.

## 08 — The operators watch everything

A modern data centre produces a continuous stream of measurements. Sensors report temperatures, humidity, electrical load, airflow, equipment status and network conditions. Monitoring systems combine those readings so operators can see when something changes.

A control room may show alarms, equipment maps and power or cooling trends. Automated systems can help identify unusual patterns, but people still need clear procedures for maintenance, configuration and emergency response.

One common efficiency measure is power usage effectiveness, or PUE. It compares the total energy entering the facility with the energy used by its IT equipment. A value closer to one means less overhead energy is being used for supporting infrastructure. It does not, by itself, measure how useful the computing is or whether the electricity is low-carbon.

Uptime Institute reported that average PUE had changed little for six consecutive years by its 2025 survey. Efficiency is not solved by one clever cooling system; it depends on the whole facility and the workload inside it.

## 09 — Water, weather and trade-offs

Cooling choices depend on local conditions. Some facilities use water to carry heat away because evaporative cooling can reduce electricity use compared with certain air-based alternatives. But water use matters, especially where local supplies are under pressure.

Google says it assesses local watershed conditions when choosing cooling methods and considers alternatives such as recycled water or air cooling in high-risk locations. Its 2026 sustainability information reports that 87 percent of its 2025 freshwater withdrawals came from sources classified as having low or medium risk of water depletion or scarcity. That is a company-reported figure for Google's operations, not an industry-wide statistic.

Other sites may have different climates, energy sources, water availability and cooling technologies. A design that works well in one region may be unsuitable in another.

The goal is not simply to minimise electricity or water in isolation. Engineers must balance reliability, energy, water, emissions, local resources and the needs of the people who live nearby.

## 10 — A building that behaves like a utility

The cloud is often described as software, but its physical foundation is an industrial system. Electricity enters through grid connections and transformers. Servers turn that energy into calculations. Networks move information between machines and users. Cooling equipment carries heat away. Sensors and operators keep the system within safe operating limits.

The International Energy Agency reported in April 2026 that data-centre electricity use rose by 17 percent in 2025, while global electricity demand grew by about three percent. AI-focused data centres grew even faster. Those figures help explain why power availability, cooling design and efficient hardware have become major engineering questions.

The next time an online service responds in a fraction of a second, remember the building behind it. The cloud is not weightless. It is a network of machines, power systems and cooling loops, working together so that a digital request can become a real answer.
