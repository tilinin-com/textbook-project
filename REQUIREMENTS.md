# Textbook project

This is a project which is intended to be as self-descriptive, as indicative and to have properties as obvious as it is only possible. It's name "textbook-project" emphasizes that it has classic and straight-forward microservices structure and most iconic implementations of every possible scenario. Idea is to use it during learning of different infrastructure technologies, e.g.: docker-compose, kubernetes, prometheus, graphana and later - AWS.

# Functionality
Project implements different textbook operations whereof results can be plotted, like evaluate complex exponent or compute Fourier Transform.

# Mandatory concepts to follow
* Lightweight. Each microservice must be as light in terms of resources consumption as possible.
* deployment from scratch should preserve sequence given in microservices list
* programming language is python
* visualization stack is Plotly: `workhorse` builds figures with the `plotly` Python package and stores them as figure JSON; `hall` renders them in-browser with `plotly.js`. No server-side image rendering.


# Basic architecture
Project consists of microservices:
  * 3rd-party: alpine build of postgresql database with the `pgmq` extension installed, which provides an in-database message queue
  * housekeeper: microservice that performs data maintenance jobs on schedule in cron-like fashion.
  * workhorse: microservice that performs data transformations
  * gate: http API service, that accepts, validates and queues input data
  * hall: human interface with data submission form, minimal dashboard and result viewer.


# Workflows
## General workflow
* user opens hall via browser and browser shows screen which has:
  - file submission form element and 50x200px submit button to the right of file input element
  - below input elements lies table that shows information about previous data-processing request with following information:
    - submission date
    - name of data transaction
    - processing status (new, processing, done or error)
    - "view result" clickable text if status is "done" or "error"
* user enters data request by choosing local file with yaml content and submits it via xmlhttprequest object (put method)
* hall sends document to gate which:
  - validates yaml data, either it has known "type" and if all required fields are present
  - inserts row into `data` table with columns:
    - "id": bigserial
    - "received\_at": current timestamp
    - "processing\_start": null
    - "processing\_stop": null
    - "input": original yaml converted to minified json
    - "name": name field extracted from original yaml
    - "type": type field extracted from original yaml
    - "status": "new"
    - "result": null
  - enqueues the just-assigned "id" onto the pgmq "new" queue in the **same database transaction** as the insert above (so the row and the queue message either both appear or neither does)
* workhorse periodically reads from the pgmq "new" queue (using a visibility timeout so an in-flight message is hidden from other consumers) and upon receiving a message:
  - gets "input" from database, parses it
  - sets database fields:
    - "processing\_start": current timestamp
    - "status": "processing"
  - performs necessary calculations
  - if any error happened - sets database fields:
    - "processing\_stop": current timestamp
    - "status": "error"
    - "result": json document with single "error" field containing comprehensive description of what went wrong (NOT a Plotly figure)
  - if calculations completed without problems - sets database fields:
    - "processing\_stop": current timestamp
    - "status": "done"
    - "result": Plotly figure JSON document of the form `{"data": [...], "layout": {...}}`, ready to be passed directly to `Plotly.newPlot` on the client; contents of `data`/`layout` depend on current "type"
  - after the database update (whether "done" or "error"), acknowledges the queue message via `pgmq.delete` so it is not redelivered
* housekeeper service periodically removes all database records from "data" table where "processing\_stop" time is more than X seconds OR record is not in Y most recent rows, where X is consumed from environment variable "MAX\_DATA\_AGE" and equals to 3600 seconds by default and Y is taken from "MAX\_DATA\_COUNT" and is 10 by default. Data polling interval is consumed from "DATA\_POLL\_INTERVAL" environment variable and is 300 seconds by default. It is absolutely possible that after a while there will be 0 rows in `data table`
* hall UI periodically refreshes entire content of "data" database table in own html table below input form. If user clicks "view result":
  - if row's "status" is "done": open popup DIV and call `Plotly.newPlot(div, result.data, result.layout)` to render the interactive plot.
  - if row's "status" is "error": open popup DIV and display the `result.error` text.
* for now this general workflow holds for all possible data types, what makes difference is exact input data.

## Result document format

Every successful computation in `workhorse` produces the same shape of `result`: a Plotly figure JSON document, i.e. `{"data": [...], "layout": {...}}`. This shape is what `plotly.js` accepts directly in the browser, so `hall` does not need to interpret or transform it.

Server side: `workhorse` builds the figure with `plotly.graph_objects` and stores `fig.to_dict()` in the `result` column. `hall` includes `plotly.js` from a CDN and renders the result with a single `Plotly.newPlot` call inside the popup DIV.

Failure case: when `status == "error"`, `result` is instead `{"error": "<description>"}` and `hall` shows the message as text in the popup.

## complex exponent workflow
Document format will be:
        type: complex_exponent
        name: some name
        magnitude: real number
        shift: complex number
        frequency: positive number
        phase: real number

## Fourier transform
TBD in release 2.