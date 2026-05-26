# Application for Independent Software Engineer Consultant

**Tender:** Recruitment of Independent Software Engineer Consultant for the Development of the AgInfo Web Application  
**Client:** West African Science Service Centre on Climate Change and Adapted Land Use (WASCAL)  
**Applicant:** Stephen Amankwah  
**Email:** stephen.amankwah@meteo.gov.gh  
**Phone:** +233 243 999 631  
**Date:** 18 May 2026

---

## 1. Cover Letter

P. O. Box LG 87  
Accra, Ghana  
18 May 2026

The Executive Director  
West African Science Service Centre on Climate Change and Adapted Land Use  
Accra, Ghana

Dear Sir/Madam,

**Application for Independent Software Engineer Consultant for the Development of the AgInfo Web Application**

I am writing to submit my application for the consultancy to develop the AgInfo web application under the CICLES initiative. The tender calls for a software consultant who can design, develop, test, deploy and document an agro-climatic decision-support web application for agricultural users (WASCAL, 2026). I currently work with the Ghana Meteorological Agency as a Meteorological Technician in agrometeorology and climate services, and I also have a Computer Science background with practical experience in full-stack software development, climate-data processing and digital climate information systems.

This assignment is strongly aligned with the work I already do. At GMet, I contribute to agrometeorological services for farmers and agriculture stakeholders, process climate and forecast datasets, and develop digital tools that help transform technical climate information into usable advisory products. I have built APIs, dashboards and user-facing platforms using Python, FastAPI, PostgreSQL, React, Next.js and Node.js, and I regularly work with geospatial and climate datasets using tools such as ArcGIS, QGIS, CDT, DSSAT, CRAFT, GCM and C3S data.

My experience fits the AgInfo assignment because I understand both sides of the work: the software engineering required to build and deploy a reliable web application, and the climate-service context in which the tool will be used by technical teams, extension officers and decision-makers. I have worked on rainfall, temperature and solar radiation data pipelines, developed Python and R scripts for forecast analysis, supported seasonal forecast products, and helped build digital platforms that present climate and agricultural information in simple, practical formats.

For this consultancy, I propose to develop AgInfo as a user-friendly operational web application that can process climate and agro-climatic datasets, support predictive outputs for false onset, extreme rainfall, dry spells and drought risk, and present results through clear visualisations, summaries and downloadable outputs. This is important because climate services become more useful when scientific information is translated into decision-oriented products that match users' real planning needs (Vaughan & Dessai, 2014; Tall et al., 2018). My approach will combine careful review of WASCAL's existing concept and datasets, structured data preparation, documented model-development workflows, iterative prototype development, testing with WASCAL's technical team, deployment, documentation and handover.

I hold an HND in Computer Science from Kumasi Technical University and I am currently completing a BSc in Computer Science at Kwame Nkrumah University of Science and Technology, expected around August 2026. Although the tender indicates a Master's degree as the preferred minimum qualification, I respectfully request that WASCAL considers my more than seven years of direct professional experience in agrometeorology, climate services, data processing and software development as strong practical evidence of my suitability for this assignment.

I would be grateful for the opportunity to support WASCAL in finalising and deploying AgInfo as a useful climate-service tool for agricultural decision support in West Africa. Please find below my technical proposal, methodology, work plan, CV summary, evidence of previous work and financial proposal.

Yours faithfully,  

**Stephen Amankwah**  
Ghana Meteorological Agency

---

## 2. Technical Proposal

### 2.1 Understanding of the Assignment

WASCAL is developing AgInfo as an operational agro-climatic information web application under the CICLES initiative. The application is expected to transform climate observations, forecast products and agro-climatic indicators into decision-support information for agriculture (WASCAL, 2026). The tool should help users interpret climate and agro-climatic data, generate useful outputs, and support climate-informed agricultural decisions. This is relevant because agriculture in West Africa is highly exposed to rainfall variability and climate risks, with important implications for planting decisions, crop performance and food security (Sultan & Gaetani, 2016).

The main technical need is to build a complete web application that can:

- process climate and agro-climatic datasets;
- generate or integrate predictive outputs for false onset, extreme rainfall, dry spells and drought risk;
- allow users to select locations, periods, parameters and indicators;
- present outputs through clear visualisations and summaries;
- support downloads where useful;
- allow regular data updates;
- be tested, deployed, documented and handed over to WASCAL.

My understanding is that AgInfo should not be only a dashboard. It should be an operational tool that connects data processing, model outputs, user interaction, visualisation, deployment and documentation in one maintainable system. A practical climate service should move beyond raw forecasts and datasets by converting them into information that users can understand, trust and apply in decisions (Hansen et al., 2011; Vaughan & Dessai, 2014).

### 2.2 Relevant Experience

My background is directly connected to the assignment. I work in agrometeorology and climate services at the Ghana Meteorological Agency, where I support operational weather and climate information products for agriculture. I have also built software systems that help users access and interpret climate and agricultural information.

Relevant experience includes:

- development of web-based agrometeorological dashboards and APIs;
- processing of rainfall, temperature and solar radiation datasets;
- use of Python and R for forecast analysis, verification and post-processing;
- work with seasonal forecast products and agricultural advisories;
- use of DSSAT and CRAFT for crop modelling and climate-related agricultural analysis;
- work with GCM and C3S climate datasets;
- geospatial work with ArcGIS, QGIS, CDT and web map integration;
- development of FastAPI and PostgreSQL-backed weather APIs;
- development of React, Next.js and Node.js platforms for climate and agriculture use cases;
- deployment and maintenance of production web applications;
- documentation, handover and training for technical and non-technical users.

This mix of climate-service experience and software engineering experience is important for AgInfo, because the application must be technically reliable while still being practical for agricultural decision support.

### 2.3 Proposed Technical Approach

I propose to deliver AgInfo through six work streams.

**1. Requirements, architecture and inception**

I will begin by reviewing the existing AgInfo concept, workflow diagrams, datasets and technical specifications. I will work with the WASCAL and CICLES teams to confirm user groups, core indicators, expected outputs, data sources, update frequency, deployment requirements and access conditions. This early alignment is important because climate-service design is strongest when developers and technical experts work with the intended users and institutional owners of the service (Vaughan & Dessai, 2014; Tall et al., 2018). The result will be a short inception report and technical specification note.

**2. Data preparation and indicator workflow**

I will organise the datasets required for the agreed indicators, including false onset, extreme rainfall, dry spells and drought-related indicators. The work will include cleaning, formatting, quality checks, metadata organisation and preparation of model-ready datasets. Where appropriate, the workflow can use station data together with reanalysis or gridded climate datasets, since products such as ERA5 and ERA5-Land provide consistent climate and land-surface information that can support agricultural climate applications when carefully validated locally (Hersbach et al., 2020; Munoz-Sabater et al., 2021). I will keep the processing scripts documented and reproducible so WASCAL can update or extend them later.

**3. Predictive modelling and agro-climatic indicators**

I will develop or integrate predictive models and indicator-calculation workflows for the selected agro-climatic risks. The models will be kept practical, transparent and reproducible. For onset, cessation and dry spell related indicators, I will draw on established agrometeorological and African rainfall-season methods, while adapting thresholds to the agreed agro-ecological context and available data (Sivakumar, 1988; Dunning et al., 2016; Amekudzi et al., 2015). Where machine learning is appropriate, I will use documented Python workflows. Where statistical or threshold-based approaches are more suitable, I will apply them clearly and explain the assumptions.

**4. Web application development**

I will build the AgInfo application using Streamlit or another framework agreed with WASCAL. The interface will allow users to select locations, periods, parameters and indicators, view results, access summary outputs and download relevant information. The application will be designed for technical users, extension actors and decision-makers, with clear navigation and readable visual outputs. The design will focus on decision-relevant outputs because the value of climate information depends not only on technical accuracy but also on whether users can interpret and apply the information in time-sensitive decisions (Hansen et al., 2011; Tall et al., 2018).

**5. Integration, testing and deployment**

I will integrate the data-processing and prediction modules into the application, test the system with WASCAL, resolve bugs, improve performance where needed, and deploy the final version on a server or hosting environment agreed with WASCAL. The deployment will include basic configuration, access management, security considerations and deployment documentation.

**6. Documentation and handover**

I will provide source code, technical documentation, user guidance, administrator guidance and a handover session for WASCAL staff. The goal is to leave WASCAL with a system that can be operated, maintained and improved after the consultancy.

---

## 3. Proposed Methodology

I will use an iterative and practical delivery method. The assignment is short, so the work must move quickly while still keeping enough structure for quality and handover.

### Phase 1: Inception and System Design

The first week will focus on understanding the existing AgInfo materials and agreeing on the implementation path. I will review the concept note, workflow diagrams, available datasets, expected outputs and user needs. I will then prepare a technical specification that defines the application modules, data flow, indicator workflows, technology stack, deployment plan and work schedule. This will follow a co-design logic so that the application responds to operational climate-service needs rather than only technical possibilities (Vaughan & Dessai, 2014; Tall et al., 2018).

### Phase 2: Data Processing and Model Preparation

I will prepare the datasets required for the agro-climatic indicators. This will include data cleaning, harmonisation, metadata organisation and quality checks. I will develop documented scripts for preprocessing and indicator generation. The scripts will be written so that future updates can be done without rebuilding the system from scratch. Rainfall onset, cessation and dry spell metrics are especially important for rain-fed agricultural planning in Ghana and West Africa, where changes in season timing and intra-seasonal rainfall breaks can affect planting decisions and crop risk (Amekudzi et al., 2015; Owusu & Waylen, 2013; Sivakumar, 1988).

### Phase 3: Prototype Development

I will build a first prototype of AgInfo with the core interface, basic data input/output structure, visualisation components and at least one operational prediction or indicator module. This prototype will be shared with WASCAL for feedback before the complete application is developed.

### Phase 4: Full Application Development

After the prototype review, I will complete the agreed modules for false onset, extreme rainfall, dry spell and drought risk outputs. I will improve the interface, connect the data-processing workflows to the application, add visualisations and include downloads where appropriate. The outputs will be designed to support practical agricultural advisory work, where seasonal and sub-seasonal climate information can help reduce avoidable losses and improve preparedness (Hansen et al., 2011; Sultan & Gaetani, 2016).

### Phase 5: Testing, Validation and Revision

I will test the application with WASCAL's technical team. Testing will cover functionality, data outputs, interface usability, performance and deployment behaviour. I will fix issues, refine the interface and prepare a short testing and validation report.

### Phase 6: Deployment, Documentation and Handover

The final application will be deployed to the agreed hosting environment. I will provide technical documentation, user guidance, administrator guidance, source code access and a handover/training session. I will also document how datasets and models can be updated in future.

---

## 4. 10-Week Work Plan

| Week | Main Activities | Expected Output |
|---|---|---|
| Week 1 | Inception meeting, review of AgInfo concept, datasets, workflows and technical requirements. Confirm architecture, indicators, user groups, deployment needs and work schedule. | Inception report and technical specification note |
| Week 2 | Data inventory, metadata review, dataset cleaning plan, preprocessing workflow design and setup of project repository. Review relevant onset, cessation, dry spell, climate-service and reanalysis literature. | Data-processing structure and repository setup |
| Week 3 | Data cleaning, formatting, quality checks and preparation of model-ready datasets. Begin indicator scripts for false onset, extreme rainfall, dry spells and drought risk. | Data-processing and model-development package |
| Week 4 | Develop initial indicator/model workflows. Build base application structure, navigation, data-loading layer and first visual components. | Internal working build |
| Week 5 | Build first functional AgInfo prototype with core interface, preliminary visualisation and at least one operational prediction/indicator module. | First AgInfo prototype |
| Week 6 | Extend modules for agreed indicators. Add location, period, parameter and indicator selection features. Improve charts, maps or summary views. | Expanded application modules |
| Week 7 | Integrate data-processing and prediction workflows into the application. Add export/download features and refine user flows. | Integrated advanced application |
| Week 8 | Complete final AgInfo application with all agreed modules, visualisations and outputs. Prepare for validation. | Advanced/final AgInfo application |
| Week 9 | Functional testing, debugging, performance checks, user feedback review and interface revision. | Testing, validation and revision report |
| Week 10 | Final deployment, documentation, source code handover, user/admin guides and training session with WASCAL staff. | Deployment and handover package |

---

## 5. Proposed Technology Stack

The final technology stack will be agreed with WASCAL during inception. My proposed stack is:

### Application Layer

- Streamlit for rapid development of the operational climate-service application;
- FastAPI if a separate API layer is required;
- React or Next.js only if WASCAL prefers a more custom frontend.

### Data Processing and Modelling

- Python;
- Pandas and NumPy for data processing;
- Xarray for gridded climate datasets where needed;
- GeoPandas for geospatial data handling;
- Scikit-learn for machine-learning workflows where appropriate;
- Matplotlib, Plotly or similar libraries for visualisation;
- R where existing workflows require it.

### Database and Storage

- PostgreSQL;
- PostGIS where geospatial database support is required;
- structured file storage for intermediate datasets and model outputs where appropriate.

### Deployment and Operations

- Git/GitHub for version control;
- Docker for containerisation where useful;
- Linux server or cloud hosting agreed with WASCAL;
- environment-based configuration;
- basic access management and deployment documentation.

### Documentation and Handover

- README and setup guide;
- technical architecture note;
- data-processing documentation;
- model/indicator workflow documentation;
- user guide;
- administrator/deployment guide;
- handover/training session.

---

## 6. Detailed CV

### Stephen Amankwah

**Phone:** +233 243 999 631  
**Email:** stephen.amankwah@meteo.gov.gh  
**Location:** Accra, Ghana  
**LinkedIn:** [Insert LinkedIn URL]  
**GitHub:** [Insert GitHub URL]  
**Portfolio:** [Insert Portfolio URL]

### Profile

Agrometeorologist and climate-data software engineer at the Ghana Meteorological Agency, with over seven years of experience supporting operational weather and climate services for agriculture. I design and build digital platforms, APIs and user interfaces that turn observational and model data into practical products for farmers, extension officers and institutional users. My work combines Python/FastAPI backends, React/Next.js frontends, geospatial tools, climate-data processing and agricultural decision-support systems.

### Education

**BSc Computer Science**  
Kwame Nkrumah University of Science and Technology, Kumasi, Ghana  
2023 - expected August 2026

**Web Development Programme**  
MEST Africa and Generation Ghana  
2024

**Higher National Diploma, Computer Science**  
Kumasi Technical University, Ghana  
2013 - 2016

### Technical Skills

**Programming:** Python, R, JavaScript, TypeScript, HTML, CSS  
**Web and APIs:** FastAPI, RESTful APIs, React, Next.js, Node.js, TailwindCSS  
**Data and Modelling:** climate data processing, statistical analysis, DSSAT, CRAFT, GCM, C3S, forecast post-processing, data visualisation  
**Geospatial:** ArcGIS, QGIS, CDT, web map integration and visualisation  
**Databases:** PostgreSQL, Firebase, SQLite  
**DevOps and Tools:** Git/GitHub, Docker, CI/CD basics, Trello, cloud deployment  
**Domain:** agrometeorological services, seasonal forecast applications, climate information systems, digital advisory platforms

### Professional Experience

**Meteorological Technician - Agrometeorology and Climate Services**  
Ghana Meteorological Agency, Accra  
January 2019 - Present

- Contribute to agrometeorological bulletins, seasonal forecasts and decision-support materials for farmers, extension officers and agriculture stakeholders.
- Work with climate and geospatial datasets, including GCM and C3S data, to support map-based climate information and web-based climate products.
- Use DSSAT within the CRAFT platform to model and simulate crop yields and translate climate projections into practical advisories.
- Design and implement web-based agrometeorological dashboards and APIs that ingest, process and disseminate seasonal forecasts and advisory products.
- Manage and improve GMet's public-facing web presence and digital climate information products.
- Develop and maintain Python and R tools to analyse, verify and post-process weather and seasonal forecast data.

**IT Technician, National Service**  
SDA Hospital, Kwadaso  
September 2016 - August 2017

- Supported and maintained computer systems and network infrastructure for clinical and administrative operations.
- Performed software installations and hardware troubleshooting to reduce downtime and improve system reliability.

### Selected Climate and Software Projects

**GMet Weather API and WhatsApp Chatbot**

- Built a national weather API using FastAPI and PostgreSQL to provide programmatic access to official GMet weather and climate data.
- Developed a WhatsApp chatbot using Twilio to allow farmers and the public to query forecasts and observations through chat.

**Agromet and TriAgro AI Platforms**

- Led full-stack development of agrometeorology and AI-enabled advisory platforms using React, Node.js and AI services.
- Integrated climate and crop information into user-friendly web interfaces for farmers, extension agents and agribusinesses.

**Climate Atlas and Web Climate Platforms**

- Contributed to a web-based climate atlas for Ghana with APIs and frontend components for climate statistics and projections.
- Designed reusable React components for browsing products, viewing datasets and accessing maps.

**Other Production Web Applications**

- Architected and delivered platforms including BirthLink Ghana, SkillLink, TeleKiosk, a real estate asset tracker, PlasterPro, Fowohodie Kits, KingPlast, Smart Irrigation and Organifert.
- Integrated services such as payment gateways, messaging platforms and hosting providers including Vercel and Netlify.

### Courses and Training

- Web Development Fundamentals, IBM SkillBuild, 2024.
- Master Flutter REST API Development, Udemy, 2024.
- HP LIFE Online Course on Effective Leadership, 2024.
- 15th International Workshop on Climate Variability and Predictions, UCAR-NOAA, 2023.
- Linux and Python Training, Ghana Space Science and Technology Institute, 2022.

### Publications

- Shelia, V., Opoku, N.K., Amankwah, S., Martey, F.S., Ouedraogo, Y., Traore, P.C.S. and Hoogenboom, G. (2023). Crop Model Based Spatial Yield Forecasting Using CRAFT: Case Study for Ghana. ASA, CSSA, SSSA International Annual Meeting.
- Asilevi Junior, P., Opoku, N.K., Martey, F., Setsoafia, E., Ahafianyo, F., Quansah, E., Dogbey, F., Amankwah, S. and Padi, M. (2022). Development of High Resolution Cloud Cover Climatology Databank Using Merged Manual and Satellite Datasets over Ghana, West Africa. Atmosphere-Ocean, 60(5), 566-579.

### Referees

**Dr. Eric Asuman**  
Director General, Ghana Meteorological Agency  
Email: eric.asuman@meteo.gov.gh  
Phone: +233 244 145 969

**Dr. Ignatius Kweku Williams**  
Deputy Director General, Operations, Ghana Meteorological Agency  
Email: ignatius.williams@meteo.gov.gh  
Phone: +233 243 330 445

**Mr. Nana Kofi Opoku**  
Head, Agrometeorology Unit, Ghana Meteorological Agency  
Email: nana.opoku@meteo.gov.gh  
Phone: +233 551 496 489

---

## 7. Evidence of Previous Work

The following work demonstrates my ability to deliver the AgInfo assignment.

### GMet Weather API

Built a FastAPI and PostgreSQL-based weather API to provide structured access to official weather and climate data. This is relevant to AgInfo's need for organised data access, backend workflows and operational climate-service delivery.

**Link:** [Insert link or repository if public]

### GMet WhatsApp Weather Chatbot

Developed a Twilio-based WhatsApp chatbot that allows users to query forecasts and observations through a familiar communication channel. This is relevant to AgInfo's future potential for last-mile communication and advisory dissemination.

**Link:** [Insert link, demo or screenshots]

### Agromet and TriAgro AI Platforms

Led full-stack development of platforms that combine climate, crop and advisory information for farmers, extension agents and agribusinesses. These platforms show my ability to build climate and agriculture decision-support tools with user-friendly interfaces.

**Links:** [Insert Agromet/TriAgro links]

### Climate Atlas and Climate Web Platforms

Contributed to climate atlas-style web pages that expose climate statistics and projections through maps, charts and data browsing interfaces. This is relevant to AgInfo's need for climate data visualisation and spatial interpretation.

**Link:** [Insert link or screenshots]

### Other Web Applications

Delivered several production web applications across health, skills, agriculture, e-commerce and asset management. These projects demonstrate my ability to design, build, deploy and maintain reliable web applications.

**Links:** [Insert selected portfolio links]

---

## 8. Financial Proposal

**Currency:** FCFA and EUR  
**VAT:** Excluding VAT  
**Assignment Duration:** Approximately 10 weeks

### Option A: Lump Sum Proposal

| Description | Amount |
|---|---:|
| Total professional fee for 10-week consultancy | [Insert amount in FCFA] |
| Equivalent amount in EUR | [Insert amount in EUR] |

The lump sum covers software development, data-processing workflows, model/indicator integration, testing, deployment support, documentation, reporting and handover/training.

### Suggested Payment Schedule Aligned with WASCAL Milestones

| Milestone | Percentage | Amount in FCFA | Amount in EUR |
|---|---:|---:|---:|
| Approval of inception report and technical specification note | 10% | [Insert] | [Insert] |
| Submission and approval of data-processing/model-development package | 20% | [Insert] | [Insert] |
| Submission and approval of first prototype | 25% | [Insert] | [Insert] |
| Submission and approval of final application | 25% | [Insert] | [Insert] |
| Deployment, documentation and handover accepted by WASCAL | 20% | [Insert] | [Insert] |
| **Total** | **100%** | **[Insert]** | **[Insert]** |

### Notes

- The amount is exclusive of VAT.
- Any travel, accommodation or field mission costs outside normal remote/office-based delivery should be agreed separately with WASCAL.
- The final amount can be adjusted after the inception meeting if the scope, hosting requirements or data volume changes significantly.

---

## 9. References

Amekudzi, L. K., Yamba, E. I., Preko, K., Asare, E. O., Aryee, J., Baidu, M., & Codjoe, S. N. A. (2015). Variabilities in rainfall onset, cessation and length of rainy season for the various agro-ecological zones of Ghana. *Climate, 3*(2), 416-434. https://doi.org/10.3390/cli3020416

Dunning, C. M., Black, E. C. L., & Allan, R. P. (2016). The onset and cessation of seasonal rainfall over Africa. *Journal of Geophysical Research: Atmospheres, 121*(19), 11405-11424. https://doi.org/10.1002/2016JD025428

Hansen, J. W., Mason, S. J., Sun, L., & Tall, A. (2011). Review of seasonal climate forecasting for agriculture in sub-Saharan Africa. *Experimental Agriculture, 47*(2), 205-240. https://doi.org/10.1017/S0014479710000876

Hersbach, H., Bell, B., Berrisford, P., Hirahara, S., Horanyi, A., Munoz-Sabater, J., Nicolas, J., Peubey, C., Radu, R., Schepers, D., Simmons, A., Soci, C., Abdalla, S., Abellan, X., Balsamo, G., Bechtold, P., Biavati, G., Bidlot, J., Bonavita, M., De Chiara, G., Dahlgren, P., Dee, D., Diamantakis, M., Dragani, R., Flemming, J., Forbes, R., Fuentes, M., Geer, A., Haimberger, L., Healy, S., Hogan, R. J., Holm, E., Janiskova, M., Keeley, S., Laloyaux, P., Lopez, P., Lupu, C., Radnoti, G., de Rosnay, P., Rozum, I., Vamborg, F., Villaume, S., & Thepaut, J.-N. (2020). The ERA5 global reanalysis. *Quarterly Journal of the Royal Meteorological Society, 146*(730), 1999-2049. https://doi.org/10.1002/qj.3803

Munoz-Sabater, J., Dutra, E., Agusti-Panareda, A., Albergel, C., Arduini, G., Balsamo, G., Boussetta, S., Choulga, M., Harrigan, S., Hersbach, H., Martens, B., Miralles, D. G., Piles, M., Rodriguez-Fernandez, N. J., Zsoter, E., Buontempo, C., & Thepaut, J.-N. (2021). ERA5-Land: A state-of-the-art global reanalysis dataset for land applications. *Earth System Science Data, 13*, 4349-4383. https://doi.org/10.5194/essd-13-4349-2021

Owusu, K., & Waylen, P. R. (2013). The changing rainy season climatology of mid-Ghana. *Theoretical and Applied Climatology, 112*(3-4), 419-430. https://doi.org/10.1007/s00704-012-0736-5

Sivakumar, M. V. K. (1988). Predicting rainy season potential from the onset of rains in southern Sahelian and Sudanian climatic zones of West Africa. *Agricultural and Forest Meteorology, 42*(4), 295-305. https://doi.org/10.1016/0168-1923(88)90039-1

Sultan, B., & Gaetani, M. (2016). Agriculture in West Africa in the twenty-first century: Climate change and impacts scenarios, and potential for adaptation. *Frontiers in Plant Science, 7*, 1262. https://doi.org/10.3389/fpls.2016.01262

Tall, A., Coulibaly, J. Y., & Diop, M. (2018). Do climate services make a difference? A review of evaluation methodologies and practices to assess the value of climate information services for farmers: Implications for Africa. *Climate Services, 11*, 1-12. https://doi.org/10.1016/j.cliser.2018.06.001

Vaughan, C., & Dessai, S. (2014). Climate services for society: Origins, institutional arrangements, and design elements for an evaluation framework. *Wiley Interdisciplinary Reviews: Climate Change, 5*(5), 587-603. https://doi.org/10.1002/wcc.290

WASCAL. (2026). *Tender notice: Recruitment of independent software engineer consultant for the development of the AgInfo web application*. West African Science Service Centre on Climate Change and Adapted Land Use. https://wascal.org/tender-notice/

---

## 10. Declaration

I confirm that the information provided in this application is accurate to the best of my knowledge. I am available to discuss the assignment with WASCAL and to provide further evidence of my experience, portfolio links, certificates or references upon request.

**Name:** Stephen Amankwah  
**Signature:** ___________________________  
**Date:** 18 May 2026
