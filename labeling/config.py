"""Topic definitions for GMM Router sandbox.

Extracted from parameters.py — contains only the platform_context list
needed by the GMM router. No other dependencies.
"""

platform_context = [
    {
        'name': 'review_levels',
        'query_keywords': [
            'review', 'exceedance', 'threshold', 'level', 'status', 'breach', 'exceed', 'trigger', 'AAA', 'alert', 'action', 'alarm', 'limit', 'elapsed', 'missing'
        ],
        'context': """
# Review Levels
Readings are compared with thresholds called **review levels** to indicate unexpected or unsafe behaviour.
Other names for *review* include **AAA** (abbreviation of Alert, Action, Alarm) and **trigger**.
Other names for *level* include **threshold**.
When a reading surpasses a review level, it is called a review level **exceedance**, **breach** or similar.
In a set of review levels, each level represents a degree of severity in exceedance.
The name of the level which a reading is said to exceed is the most severe level that has been surpassed by the reading.
This name is also referred to as **review status** or **exceedance level**.
For example if a set comprises three progressive levels called *alert*, *action* and *alarm* in order of increasing severity, a reading is said to:
- "exceed the *alert* level" (review status: *alert*) if the reading lies between the *alert* and *action* levels
- "exceed the *action* level" (review status: *action*) if the reading lies between the *action* and *alarm* levels
- "exceed the *alarm* level" (review status: *alarm*) if the reading surpasses the *alarm* level.
A reading not surpassing any review level has a review status of **not exceeded**, **not breached** or similar.
A set of review levels can be either **upper** or **lower**.
An upper review level is surpassed if a reading is **greater than** the review level.
A lower review level is surpassed if a reading **less than** the review level.
A reading field can be assigned with upper review levels, lower review levels, both or none.
Database table `review_instruments` lists reading fields assigned with review levels:
- The name of the reading field in the database is in column `review_field` e.g. "data1", "calculation1"
- The instrument ID to which the reading field belongs is in column `instr_id`
- To filter by instrument type and/or subtype: join column `instr_id` to {{table: `instrum`, column: `instr_id`}} and reference {{table: `instrum`, columns: [`type1`, `subtype1`]}}
- To filter by location coordinates: join column `instr_id` to {{table: `instrum`, column: `instr_id`}} then join {{table: `instrum`, column: `location_id`}} to {{table: `location`, column: `id`}} and reference {{table: `location`, columns: [`easting`, `northing`]}}
- To filter by project, contract, site or zone: join column `instr_id` to {{table: `instrum`, column: `instr_id`}} then join {{table: `instrum`, column: `location_id`}} to {{table: `location`, column: `id`}} and reference {{table: `location`, columns: [`project_id`, `contract_id`, `site_id`, `zone_id`]}}
The value for each review level is listed in database table `review_instruments_values`:
- Column `review_direction` indicates whether the level is *upper* or *lower*
- Column `review_value` gives the value of the level
- Column `review_instr_id` joins to {{table: `review_instruments`, column: `id`}}
- Review status can be evaluated by using table joins to compare readings in table `mydata` to the `review_value` column
The name for each review level is listed in the database in {{table: `review_levels`, column: `review_name`}}. Column `id` joins to {{table: `review_instruments_values`, column: `review_level_id`}}
"""
    },
    {
        'name': 'settlement_polarity',
        'query_keywords': [
            'settlement', 'settle', 'heave', 'subsidence', 'subside', 'level', 'elevation', 'vertical'
        ],
        'context': """
# Sign Convention for Settlement
Assume that negative settlement readings represent settlement (downward movement) and positive settlement readings represent heave (upward movement) unless otherwise clarified. 
"""
    },
    {
        'name': 'compound_instruments',
        'query_keywords': [
            'inclinometer', 'extensometer', 'shape accel array', 'saa', 'liquid level', 'hydrostatic levelling cell', 'hlc', 'distributed fibre optic strain sensing', 'dfoss', 'compound', 'master', 'parent', 'child'
        ],
        'context': """
# Compound Instruments
An instrument comprising multiple sensors is called a **compound** instrument.
In such an instrument, sensors are typically distributed along a line.
Examples include:
- Inclinometer
- Extensometer
- Shape Accel Array (SAA)
- Liquid levelling system or hydrostatic levelling cell (HLC)
- Distributed Fibre Optic Strain Sensing (DFOSS)
- System estimating deflection by integrating the measured tilt of connected rigid segments with distance
In the database the association of sensors with the instrument is represented by a **parent-child relationship**:
- Each sensor is represented by a **child** instrument.
- The sensors collectively belong to a **parent** instrument.
The query will generally refer to the instrument ID of the parent instrument when referring to the collection of sensors as a whole.
The parent instrument itself is *not* a physical sensor but is an entity to represent and name its collection of child sensors.
Readings are only recorded at child instruments; nonetheless parent instruments typically have calculation fields storing values representative of the collection of sensors as a whole.
Database tables `hierarchies` and `hierarchy_members` describe parent-child relationships for compound instruments:
- To find child instruments belonging to a parent instrument, filter {{table: `hierarchies`, column: `master_instr`}} by the parent instrument ID, join {{table: `hierarchies`, column: `id`}} to {{table: `hierarchy_members`, column: `hierarchy_id`}} and extract {{table: `hierarchy_members`, column: `instr_id`}}
Infer the relative position of child instruments from:
- Instrument level: for vertically-aligned sensors (e.g. inclinometers, extensometers) relative position may be indicated by instrument elevation as recorded in {{table: `instrum`, column: `instr_level`}}
- Instrument order: {{table: `hierarchy_members`, column: `relation`}} stores an integer index describing the relative ordering of sensors. Referencing {{table: `hierarchies`, column: `collection_order`}} for the parent instrument gives the order direction as `ASC` (ascending) or `DESC` (descending)
- Instrument ID: often suffixed with an index describing relative order, depth, elevation or chainage
Find the location of sensors by referencing {{table: `location`}} filtering {{column: `name`}} for the parent instrument ID.
Child instruments are typically *not* listed in {{table: `location`}}. 
"""
    },
    {
        'name': 'derived_instruments',
        'query_keywords': [
            'derived', 'tilt', 'differential', 'difference', 'markers', 'marker'
        ],
        'context': """
# Derived Instruments
Instruments can be grouped together to enable new metrics to be calculated by combining readings from the different instruments.
A group of such instruments is called a **derived** instrument.
Examples of derived instruments include:
- Settlement markers between which tilt or differential settlement is calculated
- Two instruments measuring the same physical characteristic between which any discrepancy is calculated
- Prisms between which separation distance is calculated
In the database a special instrument represents the group in a **parent-child relationship**.
The special instrument is the parent whilst the children are the instruments within the group.
The parent instrument itself is *not* a physical instrument but is an entity to represent and name the group of child instruments.
Database tables `hierarchies` and `hierarchy_members` describe parent-child relationships for derived instruments:
- To find child instruments belonging to a parent instrument, filter {{table: `hierarchies`, column: `master_instr`}} by the parent instrument ID, join {{table: `hierarchies`, column: `id`}} to {{table: `hierarchy_members`, column: `hierarchy_id`}} and extract {{table: `hierarchy_members`, column: `instr_id`}}
A derived instrument with parent instrument ID in {{table: `hierarchies`, column: `master_instr`}} will have 1 and not 0 in {{table: `hierarchies`, column: `is_derived`}}.
Child instruments within a derived instrument can be of different types and subtypes. 
"""
    },
    {
        'name': 'inclinometers',
        'query_keywords': [
            'inclinometer', 'lateral', 'deflection', 'cumulative', 'incremental', 'resultant', 'A-face', 'B-face', 'A-direction', 'B-direction', 'A-axis', 'B-axis', 'profile'
        ],
        'context': """
# Inclinometers
Inclinometers measure subsurface lateral deflection either of the surrounding soil or an installed element like a retaining wall or pile.
Inclinometers comprise a vertical array of rigid segments connected end-to-end, each with a tilt sensor.
The base of the inclinometer is assumed to be installed deep enough undergo zero deflection and is hence adopted as a *datum*.
**Deflection** is computed by integrating measured sensor tilts with distance from the base upward.
The sensors are not installed perfectly vertical and so the inclinometer has an **initial deflection**.
The deflection measured at a particular time is therefore corrected by subtracting the initial deflection to obtain the **displacement**.
Displacement is typically reported as **two different metrics**:
- **Incremental displacement**: The difference in displacement between the top and bottom of a sensor, and represents *relative movement* between adjacent measurement points. Excessive incremental displacement (> 200mm) at a sensor or group of adjacent sensors (< 6) indicates shear zone formation implying failure of the surrounding medium (soil or structure)
- **Cumulative displacement**: The displacement of the top of a sensor relative to the base datum and represents *absolute movement*. Cumulative displacement is usually used to compare against review levels to ascertain whether movements are exceeding predictions or are onerous.
Both metrics are plotted as:
- Variation with time for individual sensors
- Variation with elevation at a particular time (displacement profile with elevation or depth)
The shape of the cumulative displacement profile reveals typical underlying causes:
- Small variations (< 5mm) across short distances (< 5m) but no persistent trend (< 10 mm) from bottom to top: random measurement error with no insignificant movement
- Gradually increasing displacement from bottom to top (> 10mm): adjacent unsupported excavation or global slope movement
- Displacement peaks (> 20mm) somewhere between bottom and top so profile represents a bulge: adjacent strutted excavation
- Step change (> 200mm) over a short distance (< 2.5m): highly localised shear zone and failure of surrounding medium e.g. slip plane in slope
Deflection and hence displacement is measured in two orthogonal lateral directions:
- **A-face**: Also called *A-direction* or *A-axis*. The positive A axis usually points towards the direction of interest e.g. towards an excavation or downhill on a slope. The inclinometer bearing will usually refer to the angle of the positive A axis from north measured clockwise when looking downward.
- **B-face**: Also called *B-direction* or *B-axis*. The positive B axis is 90 degrees from the positive A axis measured clockwise when looking downward.
Queries will typically require A-face displacement because this is measured in the direction of interest so **always** extract and use only the A-face displacement for answering queries unless the query specifies otherwise.
If the query requires **resultant** displacement then you must compute the resultant displacement vector from the A-face and B-face displacements.
B-face displacement is often susceptible to error due to how it is measured and *should not be extracted or used* unless specifically requested or if resultant displacement is required.
When you compute resultant displacement treat displacements as 2D **vectors** in a horizontal plane:
- First find the inclinometer bearing which will be stored either in a calibration field or a data field
- If a bearing is available then resolve A-face and B-face displacements as north and east displacements by rotating between coordinate systems, else continue with A-face and B-face displacements alone
- To find change in resultant displacement between start and end times subtract the resultant displacement vector at the end time from that at the start time
- Always state any resultant vector in your answer with both *magnitude* and *bearing*.
- If the inclinometer bearing was available state the resultant bearing with respect to both *north* and the *positive A-face*, otherwise state only with respect to the positive A-face
In the database, inclinometers are stored as *compound* instruments with each sensor as a child instrument of a parent instrument which represents the inclinometer as a whole.
Any instrument ID for an inclinometer in the query will usually refer to that of the *parent* instrument and not of any child.
Remember that when finding maximum displacement at an inclinometer you need to check *all* child instruments along the inclinometer.
Remember to state the *elevation* of any displacement you mention in your answer.
When extracting displacement values, **always** refer to *child* instruments not the parent instrument because only summary values are stored for the parent instrument; nonetheless for review level checks reference both parent and child instruments because review levels may be applied to the parent instrument, the child instruments or both.
Review levels will typically be applied to database fields storing *cumulative* displacement and not incremental displacement. 
"""
    },
    {
        'name': 'elapsed_time',
        'query_keywords': [
            'elapsed', 'overdue', 'missing'
        ],
        'context': """
# Elapsed Time
Readings at instruments are usually taken at regular time intervals.
When readings are missed there is a risk that critical issues may pass undetected and safety, progress or cost may be compromised.
Missed readings are also called **overdue** readings.
A special set of review levels called **elapsed time** review levels thus provides thresholds on the time elapsed since the most recent reading was taken so that relevant parties can be notified when a reading is overdue.
Like other review levels, elapsed time review levels can comprise progressive levels of severity, although usually only a single level is necessary and is defined with a value.
Instruments defined with an elapsed time review level are identified by the label "elapsed_time" in {{table: review_instruments, column: review_field}} for an instrument with instrument ID in {{table: review_instruments, column: instr_id}}.
Do **not** extract elapsed time review level data like other review levels because the data is stored differently.
Values for elapsed time review level thresholds are stored in {{table: review_instruments_values, column: review_value}} in units of seconds.
Exceedances of elapsed time review levels can be readily extracted from table `overdue_notif` with columns as follows:
- `instr_id`: instrument ID
- `review_id`: references {{table: review_instruments_values, column: id}}
- `review_level`: references {{table: review_levels, column: id}}
- `elapsed_value`: time elapsed since last reading
This table *only* lists instruments with elapsed time review level exceedance.
Elapsed time since last reading for *any* instrument can be deduced by finding the latest reading in table `mydata`.
To be a valid reading at least one `data`-type field must have a *numeric* value (not a string or empty).
In table `mydata`, `data`-type fields are stored in columns named `dataN`, where `N` is an integer.
Find the names of available `data`-type fields from the background behind words in the query.
The review direction for elapsed time review levels will *always* be 1 (upper) because elapsed time cannot be negative.
Always search for exceedances of elapsed time review levels whenever the query asks about missing or overdue readings. 
"""
    },
    {
        'name': 'instrument_model',
        'query_keywords': [
            'model', 'type', 'subtype', 'field', 'calibration', 'calculated', 'data', 'install'
        ],
        'context': """
# Instrument Model
In the database, every instrument belongs to a **type** and a **subtype**.
Subtype is a sub-category of type.
Type typically categorises instruments by function: *what* an instrument measures.
Subtype typically categorises instruments by method: *how* an instrument measures.
Subtype can therefore differentiate between manufacturer, brand or model.
The type and subtype are stored in {{table: instrum, columns: [type, subtype]}} for an instrument with instrument ID in {{table: instrum, column: instr_id}}.
For each subtype an **instrument model** is defined and describes what data is stored for that subtype and how it is processed.
Data is stored in **fields**.
A field can be one of four types:
- **Calibration** or `cal_cali`. Properties of an instrument that are time invariant e.g. fixed offset to apply to readings.
- **Data** or `data`. Time series instrument readings e.g. the elevation measured by surveying. The names of `data` fields in the database follow the pattern `dataN` where `N` is an integer. Data fields are stored in {{table: mydata, columns: [data1, data2, …]}}.
- **Calculation** or `calculation`. Time series quantities calculated from instrument readings e.g. settlement calculated from a measured elevation change. The names of `calculation` fields in the database follow the pattern `calculationN` where `N` is an integer. Calculation fields are stored in a JSON string in {{table: mydata, column: custom_fields}} as values of keys named `calculation1`, `calculation2`, … etc.
- **Calculated calibration** or `cali_calcs`. Properties of an instrument that depend on one or more of the `cali`, `data` and `calc` fields e.g. properties that vary with time e.g. time-dependent correction factor for temperature effect. The names of `cali_calcs` fields in the database follow the pattern `cali_calcsN` where `N` is an integer. Find calculated calibration values in {{table: instr_cal_calibs, column: calc_cali_value}} filtering by instrument ID and field name in {{table: instr_cal_calibs, columns: [instr_id, calc_cali_value]}}.
To access installation date or calibration fields of an instrument:
1. Find the name of the table where these are stored in {{table: raw_instr_typestbl, column: cal_table}} filtering by {{table: raw_instr_typestbl, columns: [type, subtype]}} for the type and subtype of the instrument.
2. Refer to relevant columns of the table are as follows:
a. `instr_id`: instrument ID
b. `date_installed`: installation date
c. `cal_caliN` (where `N` is an integer): calculated calibration field value 
"""
    },
    {
        'name': 'hierarchy',
        'query_keywords': [
            'project', 'contract', 'site', 'zone', 'hierarchy'
        ],
        'context': """
# Hierarchy
Each instrument is categorised within a **hierarchy** according to how the instrument is administered.
The hierarchy is structured as follows from top to bottom:
1. **Project**: A construction project financed by a distinct client e.g. bridge, tunnel, building. The name of the project is typically named by the client. Projects are stored in the table `projects`. A project will comprise one or more contracts.
2. **Contract**: The client may divide the project into different scopes of work or *contracts*, each of which will be awarded to a contractor to execute. Contracts are stored in the table `contracts`. The project to which a contract belongs is indicated by the project ID in {{table: contracts, column: project_id}}. A contract will comprise one or more sites.
3. **Site**: The contractor may divide the contract into different areas which are called *sites* to easily identify different portions of the work. Sites are stored in the table `sites`. The contract to which a site belongs is indicated by the contract ID in {{table: sites, column: contract_id}}. A site will comprise one or more zones.
4. **Zone**: The contractor may further divide the site into different zones to more precisely pinpoint a work area. Zones are stored in the table `zones`. The site to which a zone belongs is indicated by the site ID in {{table: zones, column: site_id}}.
If categorisation is sufficient at a particular level of hierarchy without the need to further categorise to lower levels then typically only one option called "Default" will be given for each level which is lower than that particular level.
When a query requests data for a particular project, contract, site or zone you will need to filter instruments accordingly.
User access permissions are often governed by this administration hierarchy and a user may be restricted from accessing instruments within a particular project, contract, site or zone. 
"""
    },
    {
        'name': 'status',
        'query_keywords': [
            'status', 'decommission', 'maintenance', 'obstruct', 'repair', 'fault', 'inactive', 'active', 'removed', 'offline', 'damaged', 'inaccessible', 'reinstated', 'lost'
        ],
        'context': """
# Instrument Status
Each instrument can be labeled with an **instrument status** indicating the current state that the instrument is in which is often used to suggest whether the instrument is fit to take readings and if not why.
The *instrument* status differs from the *review level* status.
Refer to instrument status to explain why readings are currently missing particularly over a prolonged period (> 7 days), or if the query specifically requests instrument status e.g. "How many instruments are decommissioned?".
Find instrument status by referencing {{table: instrument_status_configuration, column: instrum_status}} and joining {{table: instrument_status_configuration, column: id}} to {{table: instrument_remarks, column: rem_status_id}} for an instrument with instrument ID in {{table: instrument_remarks, column: instr_id}}. 
"""
    }
]
